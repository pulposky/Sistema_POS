import asyncio

import flet as ft
from controllers import ventasController as ventas_controller
from database.bd import conectar
from models import bitacoraModel
from models.adminModel import UMBRAL_STOCK_BAJO
from models.ventasModel import actualizar_producto, buscar_candidatos, listar_categorias, obtener_presentaciones
from ui.componentes import boton_accion, etiqueta, panel, vacio
from ui.tema import AZUL, BORDE, COLOR_BORRAR, COLOR_PENDIENTE, FONDO, RADIO, RADIO_PANEL, TINTA, TINTA_SUAVE
from utils.montos import leer_cantidad, leer_monto
from utils.notificaciones import mostrar_notificacion
from utils.textoBusqueda import MAXIMO, ordenar

# ============================================================================
# MÓDULO DE BÚSQUEDA Y SELECCIÓN DE PRODUCTOS (F3)
# ============================================================================
# Diálogo modal (~80 % de la ventana) que busca mientras se escribe (250 ms
# después de dejar de teclear), sin tildes ni mayúsculas, con todas las
# palabras en nombre, código o categoría (utils/textoBusqueda.py).
#
# Flujo (fase); Esc cierra en todas:
#   1. "buscar"   → campo arriba y filas de resultados; ↑/↓ mueven, Enter elige,
#                   F4 edita el producto marcado (pide editar_productos).
#   2. "edicion"  → formulario con los campos del producto.
#   3. "cantidad" → resumen del producto y cantidad; ↑/↓ suman y restan, F2 cambia
#                   la presentación, F3 vuelve a la búsqueda, Enter agrega.
#
# La carcasa (ui/shell.py) le pasa el teclado mientras está abierto
# (dialog.al_teclado).
# ============================================================================

ALTO_FILA = 64
ANCHO_PRECIO = 160
ANCHO_STOCK = 170
BORDE_CAMPO = {
    ft.ControlState.DEFAULT: ft.OutlineInputBorder(border_radius=RADIO, side=ft.BorderSide(1, BORDE)),
    ft.ControlState.FOCUSED: ft.OutlineInputBorder(border_radius=RADIO, side=ft.BorderSide(2, AZUL)),
}


def _numero(valor) -> str:
    return f"{float(valor or 0):,.10g}"


def _precio(producto) -> float:
    """Precio por unidad con la oferta vigente."""
    return ventas_controller.calcular_precio_oferta(
        producto.get('precio', 0), producto.get('descuento', 0),
        producto.get('fecha_inicio_oferta'), producto.get('fecha_fin_oferta'))


def _detalle(producto) -> str:
    """Código, categoría y presentaciones en una línea."""
    partes = (producto.get('codigo'), producto.get('categoria'),
              producto.get('presentaciones_texto') or producto.get('unidad') or 'UND')
    return "  ·  ".join(str(p) for p in partes if p)


def _aviso_stock(producto) -> list[ft.Control]:
    """Píldora «Agotado» o «Bajo»; lista vacía si hay suficiente."""
    stock = float(producto.get('stock') or 0)
    if stock <= 0:
        return [etiqueta("Agotado", ft.Colors.WHITE, COLOR_BORRAR)]
    return [etiqueta("Bajo", TINTA, COLOR_PENDIENTE)] if stock <= UMBRAL_STOCK_BAJO else []


def _atajo(tecla: str, accion: str) -> ft.Control:
    return ft.Row([
        ft.Container(ft.Text(tecla, size=12, weight=ft.FontWeight.BOLD, color=TINTA), bgcolor=ft.Colors.WHITE,
                     padding=ft.Padding.symmetric(horizontal=8, vertical=2), border=ft.Border.all(1, BORDE),
                     border_radius=4),
        ft.Text(accion, size=13, color=TINTA_SUAVE),
    ], spacing=8, tight=True)


def _texto_suficiente(texto: str) -> bool:
    """Desde 1 carácter si es un código numérico; desde 2 si es texto."""
    return len(texto) >= (1 if texto.isdigit() else 2)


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

    # Presentaciones del producto elegido, y en cuál se está escribiendo la cantidad
    presentaciones = []
    presentacion = None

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

    # -------- VISTA: BÚSQUEDA --------

    campo_busqueda = ft.TextField(
        hint_text="Buscar por nombre, código o categoría",
        prefix_icon=ft.Icons.SEARCH,
        text_size=22,
        border=BORDE_CAMPO,
        expand=True,
        autofocus=True,
        ignore_up_down_keys=True,  # las flechas mueven la selección, no el cursor
        on_change=lambda e: programar_busqueda(),
        # Enter elige el producto marcado
        on_submit=lambda e: elegir_al_enter(),
    )
    texto_conteo = ft.Text("", size=14, color=TINTA_SUAVE)

    def titulo_columna(texto, **opciones):
        return ft.Text(texto, size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE, **opciones)

    encabezado = ft.Container(
        ft.Row([titulo_columna("Producto", expand=True)]
               + ([titulo_columna("Precio", width=ANCHO_PRECIO, text_align=ft.TextAlign.RIGHT)]
                  if mostrar_precio else [])
               + [titulo_columna("Stock", width=ANCHO_STOCK, text_align=ft.TextAlign.RIGHT)], spacing=12),
        bgcolor=FONDO, padding=ft.Padding.symmetric(horizontal=24, vertical=8))

    # Filas de resultados, o el mensaje de inicio, sin resultados o error
    lista = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=0, expand=True)
    estado_vacio = ft.Container(expand=True, alignment=ft.Alignment.CENTER)

    vista_busqueda = ft.Column([
        ft.Container(ft.Row([
            campo_busqueda, texto_conteo,
            ft.IconButton(ft.Icons.CLOSE, icon_color=TINTA_SUAVE, tooltip="Cerrar (Esc)",
                          on_click=lambda e: cancelar()),
        ], spacing=16), padding=ft.Padding.only(left=24, top=16, right=16, bottom=16)),
        encabezado, lista, estado_vacio,
    ], spacing=0, expand=True)

    # -------- VISTA: EDICIÓN --------

    campo_nombre = ft.TextField(label="Nombre")
    campo_unidad = ft.TextField(label="Unidad", expand=True)
    campo_precio = ft.TextField(label="Precio", expand=True, text_align=ft.TextAlign.RIGHT)
    campo_stock = ft.TextField(label="Stock", expand=True, text_align=ft.TextAlign.RIGHT)
    campo_descripcion = ft.TextField(label="Descripción", multiline=True, min_lines=2, max_lines=4)
    # Categorías en uso en el catálogo (se llenan al abrir el formulario)
    campo_categoria = ft.Dropdown(label="Categoría", expand=True, options=[])

    vista_edicion = ft.Container(ft.Column([
        ft.Text("Editar producto", size=22, weight=ft.FontWeight.BOLD, color=TINTA),
        campo_nombre,
        ft.Row([campo_unidad, campo_categoria], spacing=12),
        ft.Row([campo_precio, campo_stock], spacing=12),
        campo_descripcion,
        ft.Row([
            boton_accion("Cancelar", ft.Icons.ARROW_BACK, lambda e: volver_a_resultados()),
            boton_accion("Guardar y continuar", ft.Icons.CHECK, lambda e: confirmar_producto_editado(),
                         tipo="cobrar"),
        ], spacing=12, alignment=ft.MainAxisAlignment.END),
    ], spacing=16, scroll=ft.ScrollMode.AUTO, width=640),
        padding=24, expand=True, alignment=ft.Alignment.TOP_CENTER)

    # -------- VISTA: CANTIDAD --------

    resumen = panel(None, bgcolor=FONDO)
    texto_unidad = ft.Text("", size=15, weight=ft.FontWeight.W_600, color=TINTA)
    campo_cantidad = ft.TextField(
        value="1", width=220, text_size=36, text_align=ft.TextAlign.CENTER,
        text_style=ft.TextStyle(weight=ft.FontWeight.BOLD),
        border=BORDE_CAMPO,
        autofocus=True,
        ignore_up_down_keys=True,
        on_change=lambda e: recalcular(),
        # Enter en cantidad confirma el producto
        on_submit=lambda e: confirmar_cantidad(),
    )
    fila_presentaciones = ft.Row(wrap=True, spacing=8, run_spacing=8, alignment=ft.MainAxisAlignment.CENTER)
    texto_equivale = ft.Text("", size=13, color=TINTA_SUAVE)
    texto_subtotal = ft.Text("", size=32, weight=ft.FontWeight.BOLD, color=TINTA)

    def boton_cantidad(icono, ayuda, paso):
        return ft.IconButton(icono, icon_size=32, icon_color=AZUL, width=64, height=64, tooltip=ayuda,
                             style=ft.ButtonStyle(side=ft.BorderSide(1, BORDE),
                                                  shape=ft.RoundedRectangleBorder(radius=RADIO)),
                             on_click=lambda e: sumar(paso))

    vista_cantidad = ft.Container(ft.Column([
        ft.Row([ft.TextButton("Volver a la búsqueda (F3)", icon=ft.Icons.ARROW_BACK,
                              on_click=lambda e: volver_a_resultados())]),
        resumen,
        ft.Column([
            texto_unidad,
            ft.Row([boton_cantidad(ft.Icons.REMOVE, "Quitar uno (↓)", -1), campo_cantidad,
                    boton_cantidad(ft.Icons.ADD, "Agregar uno (↑)", 1)],
                   spacing=12, alignment=ft.MainAxisAlignment.CENTER),
            fila_presentaciones, texto_equivale,
        ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        ft.Row([
            ft.Column([ft.Text("Subtotal", size=13, color=TINTA_SUAVE), texto_subtotal],
                      spacing=0, tight=True, visible=mostrar_precio),
            ft.Container(expand=True),
            ft.FilledButton("Agregar (Enter)", icon=ft.Icons.ADD, height=48, bgcolor=AZUL, color=ft.Colors.WHITE,
                            on_click=lambda e: confirmar_cantidad()),
        ]),
    ], spacing=12, scroll=ft.ScrollMode.AUTO, width=640, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        padding=ft.Padding.symmetric(horizontal=24, vertical=12), expand=True, alignment=ft.Alignment.TOP_CENTER)

    # -------- PIE: ERROR Y ATAJOS --------

    texto_error = ft.Text("", size=14, weight=ft.FontWeight.W_600, color=COLOR_BORRAR)
    fila_error = ft.Container(
        ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE, color=COLOR_BORRAR, size=20), texto_error],
               spacing=8, alignment=ft.MainAxisAlignment.CENTER), padding=8)
    barra_atajos = ft.Row(spacing=24)

    # -------- FUNCIONES --------

    def mostrar_error(texto=""):
        texto_error.value = texto
        fila_error.visible = bool(texto)

    def cambiar_fase(nueva):
        """Deja visible solo la vista de la fase y sus atajos (sin refrescar la ventana)."""
        nonlocal fase
        fase = nueva
        vista_busqueda.visible = fase == "buscar"
        vista_edicion.visible = fase == "edicion"
        vista_cantidad.visible = fase == "cantidad"
        mostrar_error()
        atajos = []
        if fase == "buscar":
            atajos = [("↑ ↓", "Moverse"), ("Enter", "Elegir")] + ([("F4", "Editar producto")] if exigir else [])
        elif fase == "cantidad":
            atajos = [("Enter", "Agregar"), ("↑ ↓", "Cantidad"), ("F3", "Volver a la búsqueda")]
            if len(presentaciones) > 1:
                atajos.insert(2, ("F2", "Presentación"))
        barra_atajos.controls = [_atajo(*a) for a in atajos + [("Esc", "Cerrar")]]

    def programar_busqueda():
        """Busca 250 ms después de la última tecla, cancelando la búsqueda pendiente."""
        nonlocal busqueda_pendiente
        if busqueda_pendiente:
            busqueda_pendiente.cancel()
        busqueda_pendiente = pagina.run_task(buscar_tarde)

    def consultar(texto):
        """Productos para el texto, o la excepción si no se pudo consultar."""
        if not _texto_suficiente(texto):
            return []
        try:
            candidatos = buscar_candidatos(texto)
            if not candidatos:  # el modelo también devuelve [] cuando no hay conexión
                conexion = conectar()
                if not conexion:
                    raise ConnectionError("sin conexión a la base de datos")
                conexion.close()
            return ordenar(candidatos, texto)
        except Exception as err:
            print(f"Error en la búsqueda de productos: {err}")
            return err

    async def buscar_tarde():
        texto = campo_busqueda.value.strip()
        await asyncio.sleep(0.25)
        encontrados = await asyncio.to_thread(consultar, texto)
        if campo_busqueda.value.strip() == texto:  # el usuario no siguió escribiendo
            mostrar_resultados(encontrados, texto)

    def poner_al_dia():
        """Si aún no corrió la búsqueda del texto actual, la hace ya: nunca se elige un resultado viejo."""
        nonlocal busqueda_pendiente
        texto = campo_busqueda.value.strip()
        if fase == "buscar" and texto != ultimo_buscado:
            if busqueda_pendiente:
                busqueda_pendiente.cancel()
                busqueda_pendiente = None
            mostrar_resultados(consultar(texto), texto)

    def elegir_al_enter():
        poner_al_dia()
        seleccionar_producto()

    def mostrar_resultados(encontrados, texto):
        nonlocal productos_encontrados, index_seleccionado, ultimo_buscado
        fallo = isinstance(encontrados, Exception)
        ultimo_buscado = None if fallo else texto  # tras un error, Enter reintenta
        productos_encontrados = [] if fallo else encontrados
        index_seleccionado = 0
        if fallo:
            mensaje = (ft.Icons.CLOUD_OFF, "No se pudieron consultar los productos",
                       "Revisa la conexión con la base de datos y presiona Enter para reintentar.")
        elif _texto_suficiente(texto):
            mensaje = (ft.Icons.SEARCH_OFF, f"Ningún producto coincide con «{texto}»",
                       "Prueba con menos palabras o con el código.")
        else:
            mensaje = (ft.Icons.SEARCH, "Escribe para buscar un producto",
                       "Por nombre, código o categoría; no importan las tildes ni las mayúsculas.")
        estado_vacio.content = vacio(*mensaje)
        renderizar_resultados()
        pagina.update()
        if productos_encontrados:
            pagina.run_task(mostrar_fila, 0)

    def marcar(posicion):
        """Marca otra fila y la deja a la vista; solo cambia y envía las dos filas afectadas."""
        nonlocal index_seleccionado
        posicion = max(0, min(posicion, len(productos_encontrados) - 1))
        if posicion == index_seleccionado:
            return
        anterior, index_seleccionado = index_seleccionado, posicion
        pintar_fila(anterior)
        pintar_fila(posicion)
        pagina.update(lista.controls[anterior], lista.controls[posicion])
        pagina.run_task(mostrar_fila, posicion)

    async def mostrar_fila(posicion):
        try:  # deja dos filas de contexto por encima
            await lista.scroll_to(offset=max(0, posicion - 2) * ALTO_FILA, duration=100)
        except Exception:
            pass  # el diálogo se cerró o no hay scroll: nada que mover

    def pintar_fila(posicion):
        """Colores de la fila según esté marcada; cada texto guarda en `data` su color normal."""
        fila, marcada = lista.controls[posicion], posicion == index_seleccionado
        fila.bgcolor = AZUL if marcada else None
        for texto in fila.data:
            texto.color = ft.Colors.WHITE if marcada else texto.data

    def crear_fila(posicion, prod):
        nombre = ft.Text(prod.get('nombre') or 'Sin nombre', size=18, weight=ft.FontWeight.W_600, data=TINTA,
                         max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        detalle = ft.Text(_detalle(prod), size=13, data=TINTA_SUAVE, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        stock = ft.Text(_numero(prod.get('stock')), size=18, data=TINTA)
        textos = [nombre, detalle, stock]
        columnas = [ft.Column([nombre, detalle], spacing=0, expand=True, alignment=ft.MainAxisAlignment.CENTER)]
        if mostrar_precio:
            precio = ft.Text(f"${_precio(prod):,.2f}", size=18, weight=ft.FontWeight.BOLD, data=TINTA,
                             width=ANCHO_PRECIO, text_align=ft.TextAlign.RIGHT)
            textos.append(precio)
            columnas.append(precio)
        columnas.append(ft.Row(_aviso_stock(prod) + [stock], width=ANCHO_STOCK, spacing=8,
                               alignment=ft.MainAxisAlignment.END))
        return ft.Container(
            ft.Row(columnas, spacing=12), data=textos, height=ALTO_FILA, ink=True,
            padding=ft.Padding.symmetric(horizontal=24), border=ft.Border(bottom=ft.BorderSide(1, BORDE)),
            on_click=lambda _: seleccionar_producto(posicion))

    def renderizar_resultados():
        """Una fila por producto, el conteo y el encabezado; sin productos, el mensaje que toque."""
        cuantos = len(productos_encontrados)
        lista.controls = [crear_fila(i, p) for i, p in enumerate(productos_encontrados)]
        for i in range(cuantos):
            pintar_fila(i)
        texto_conteo.value = ("" if not cuantos else f"Primeros {cuantos} resultados" if cuantos >= MAXIMO
                              else "1 resultado" if cuantos == 1 else f"{cuantos} resultados")
        encabezado.visible = lista.visible = cuantos > 0
        estado_vacio.visible = not cuantos

    def seleccionar_producto(posicion=None):
        """Elige el producto marcado (o el de la fila tocada) y pasa a la cantidad."""
        nonlocal producto_seleccionado, producto_datos_editables
        if fase != "buscar" or not productos_encontrados:
            return
        if posicion is not None:
            marcar(posicion)
        producto_seleccionado = productos_encontrados[index_seleccionado]
        producto_datos_editables = producto_seleccionado.copy()
        mostrar_cantidad()

    def editar_marcado():
        """F4: edita el producto marcado."""
        nonlocal producto_seleccionado, producto_datos_editables
        if exigir is None or fase != "buscar":
            return
        poner_al_dia()
        if not productos_encontrados:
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

        cambiar_fase("edicion")
        pagina.update()
        # Enfoco el primer campo del formulario
        pagina.run_task(enfocar_campo, campo_nombre)

    async def enfocar_campo(campo):
        """Coloca el foco en un campo de texto de forma asíncrona."""
        await campo.focus()

    async def enfocar_cantidad():
        """Con el número seleccionado: escribir 2 reemplaza el 1, no da 12."""
        await campo_cantidad.focus()
        campo_cantidad.selection = ft.TextSelection(0, len(campo_cantidad.value or ""))
        campo_cantidad.update()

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
            producto_datos_editables['precio'] = leer_monto(campo_precio.value)
            producto_datos_editables['stock'] = leer_cantidad(campo_stock.value)
            if None in (producto_datos_editables['precio'], producto_datos_editables['stock']):
                raise ValueError("Precio y stock deben ser números; el stock, sin puntos de miles")
            if producto_datos_editables['precio'] < 0:
                raise ValueError("El precio no puede ser negativo")
            producto_datos_editables['descripcion'] = campo_descripcion.value.strip()
            producto_datos_editables['categoria'] = campo_categoria.value or producto_datos_editables.get('categoria') or 'Otros'

            # Valido campos obligatorios
            if not producto_datos_editables['nombre'] or not producto_datos_editables['unidad']:
                raise ValueError("Nombre y unidad son obligatorios")

            # Guardo los cambios en la base de datos
            actualizar_producto(producto_datos_editables)
            _registrar_cambio(producto_seleccionado, producto_datos_editables)
            producto_seleccionado = producto_datos_editables.copy()
            # Al volver a la búsqueda, la fila muestra los datos nuevos
            productos_encontrados[index_seleccionado] = producto_seleccionado
            renderizar_resultados()
            mostrar_notificacion(pagina, "Producto actualizado correctamente.")
            mostrar_cantidad()
        except ValueError as err:
            mostrar_error(str(err))
            pagina.update()
        except Exception as err:
            print(f"Error al guardar el producto: {err}")
            mostrar_error("No se pudo guardar el producto (¿base de datos sin conexión?).")
            pagina.update()

    def volver_a_resultados():
        """Regresa a la búsqueda desde la edición o la cantidad, con los mismos resultados."""
        cambiar_fase("buscar")
        pagina.update()
        pagina.run_task(enfocar_campo, campo_busqueda)
        pagina.run_task(mostrar_fila, index_seleccionado)

    def mostrar_cantidad():
        """Muestra el resumen del producto elegido y enfoca la cantidad."""
        nonlocal presentaciones
        p = producto_seleccionado
        unidad = p.get('unidad') or 'UND'
        presentaciones = ventas_controller.armar_presentaciones(
            unidad, obtener_presentaciones(p.get('id_producto') or p.get('id')) if p.get('presentaciones_texto') else [])

        def dato(titulo, valor, avisos=()):
            return ft.Column([
                ft.Text(titulo, size=13, color=TINTA_SUAVE),
                ft.Row([*avisos, ft.Text(valor, size=20, weight=ft.FontWeight.BOLD, color=TINTA)],
                       spacing=8, tight=True),
            ], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END)

        resumen.content = ft.Row([
            ft.Column([
                ft.Text(p.get('nombre') or 'Sin nombre', size=22, weight=ft.FontWeight.BOLD, color=TINTA,
                        max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(f"Código {p.get('codigo') or 'sin asignar'}", size=14, color=TINTA_SUAVE),
            ], spacing=4, tight=True, expand=True),
            *([dato("Precio", f"${_precio(p):,.2f}")] if mostrar_precio else []),
            dato("Stock", f"{_numero(p.get('stock'))} {unidad}", _aviso_stock(p)),
        ], spacing=24)
        campo_cantidad.value = "1"
        cambiar_fase("cantidad")
        elegir_presentacion(presentaciones[0])

    def elegir_presentacion(opcion):
        """La cantidad se escribe en esta presentación; a la tabla siempre llegan unidades."""
        nonlocal presentacion
        presentacion = opcion
        texto_unidad.value = f"Cantidad en {opcion['nombre']}"
        fila_presentaciones.controls = [
            ft.Chip(label=o["nombre"], selected=o is opcion, on_select=lambda e, o=o: elegir_presentacion(o))
            for o in presentaciones]
        fila_presentaciones.visible = len(presentaciones) > 1
        recalcular()
        pagina.run_task(enfocar_cantidad)

    def unidades():
        """Unidades que se van a agregar (vacío cuenta como 1), o None si la cantidad no es válida."""
        cantidad = ventas_controller.numero_valido(campo_cantidad.value or 1, 0)
        return None if cantidad is None else round(cantidad * presentacion["factor"], 6) or None

    def recalcular():
        """Subtotal y equivalencia en unidades, en vivo."""
        total = unidades()
        mostrar_error()
        texto_subtotal.value = "—" if total is None else f"${total * _precio(producto_seleccionado):,.2f}"
        texto_equivale.visible = presentacion["factor"] != 1 and total is not None
        texto_equivale.value = f"= {_numero(total)} {presentaciones[0]['nombre']}"
        pagina.update()

    def sumar(paso):
        """Botones − y + y las flechas; nunca baja a 0."""
        actual = ventas_controller.numero_valido(campo_cantidad.value or 1, 0)
        nueva = 1 if actual is None else round(actual + paso, 6)
        if nueva > 0:
            campo_cantidad.value = f"{nueva:.10g}"
            recalcular()

    def confirmar_cantidad():
        """
        Procesa la cantidad ingresada, calcula el subtotal y envía
        el producto completo a la tabla de vender.py. Luego cierra el diálogo.
        """
        nonlocal producto_confirmado

        # Si ya se confirmo, no dejo agregar otra vez
        if producto_confirmado:
            return

        cantidad = unidades()
        if cantidad is None:
            mostrar_error("Escribe una cantidad mayor a 0")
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

    # Síncrono a propósito: si fuera async, Flet refrescaría la página entera en cada flecha
    def teclado(e: ft.KeyboardEvent):
        """Esc cierra; lo demás depende de la fase (Enter lo recibe el campo)."""
        paso = {"Arrow Down": 1, "Arrow Up": -1}.get(e.key)
        if e.key == "Escape":
            cancelar()
        elif fase == "buscar":
            if paso and productos_encontrados:
                marcar(index_seleccionado + paso)
            elif e.key == "F4":
                editar_marcado()
        elif fase == "cantidad":
            if paso:
                sumar(-paso)
            elif e.key == "F2" and len(presentaciones) > 1:
                elegir_presentacion(presentaciones[(presentaciones.index(presentacion) + 1) % len(presentaciones)])
            elif e.key == "F3":
                volver_a_resultados()

    # -------- DIALOG --------

    dialog = ft.AlertDialog(
        semantics_label="Buscar producto",
        bgcolor=ft.Colors.WHITE, content_padding=0, actions_padding=0, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        shape=ft.RoundedRectangleBorder(radius=RADIO_PANEL),
        content=ft.Column([
            vista_busqueda, vista_edicion, vista_cantidad, fila_error,
            ft.Container(barra_atajos, bgcolor=FONDO, padding=ft.Padding.symmetric(horizontal=24, vertical=8),
                         border=ft.Border(top=ft.BorderSide(1, BORDE))),
        ], height=alto, width=ancho, spacing=0),
        on_dismiss=cancelar
    )

    # El teclado del diálogo lo enruta la carcasa (ui/shell.py)
    dialog.al_teclado = teclado

    # Vender abre el diálogo con lo escrito en su buscador: ya sale con los resultados
    cambiar_fase("buscar")
    campo_busqueda.value = texto_inicial
    poner_al_dia()

    # Retorno el dialogo para que vender.py lo abra
    return dialog
