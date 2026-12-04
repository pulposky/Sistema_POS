"""
Vista del Panel de Administración del sistema POS (solo administradores).

Secciones: Inicio (tablero, en views/adminInicio.py), Usuarios, Productos, Negocio,
Permisos, Bitácora y Respaldo. Cada una consulta la base solo cuando se muestra.

F5 recarga la sección visible; Esc cierra el diálogo abierto (ui/shell.py).
"""

import os
import shutil
from datetime import datetime

import flet as ft

from controllers import adminController
from database.bd import DB_HOST, DB_NAME, DB_PORT, DB_USER
from models import bitacoraModel, configModel, permisosModel
from models.adminModel import UMBRAL_STOCK_BAJO
from models.ventasModel import listar_categorias
from ui.componentes import Paginador, confirmar, etiqueta, panel, vacio
from ui.shell import Contexto, Seccion
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, RADIO, TINTA, TINTA_SUAVE
from utils import exportarBitacora
from utils.marca import logo_ui, ruta_logo_guardado, titulo_ventana
from utils.notificaciones import mostrar_notificacion
from utils.permisos import CATALOGO
from views.adminImpresion import Impresion
from views.adminInicio import plata, tablero

ROLES = ["Admin", "Administrador", "Facturador"]
ESTADOS_PRODUCTO = ["activo", "inactivo"]
UNIDADES = ["UND", "Kg", "Gr", "Lt"]

# clave -> (texto, icono), en el orden del menú
SECCIONES = {
    "inicio": ("Inicio", ft.Icons.DASHBOARD_OUTLINED),
    "usuarios": ("Usuarios", ft.Icons.PEOPLE_OUTLINE),
    "productos": ("Productos", ft.Icons.INVENTORY_2_OUTLINED),
    "negocio": ("Negocio", ft.Icons.STOREFRONT_OUTLINED),
    "impresion": ("Impresión", ft.Icons.PRINT_OUTLINED),
    "permisos": ("Permisos", ft.Icons.LOCK_OUTLINE),
    "bitacora": ("Bitácora", ft.Icons.HISTORY),
    "respaldo": ("Respaldo", ft.Icons.SAVE_ALT),
}

# Qué deja hacer cada permiso de utils.permisos.CATALOGO
GRUPOS_PERMISOS = {
    "En la venta": {
        "vender": "Cobrar en el mostrador. Todos los facturadores lo tienen.",
        "vender_sin_stock": "Vender aunque el inventario no alcance; debe escribir el motivo.",
        "descuentos": "Dar descuentos hasta el tope; por encima decide un administrador.",
        "credito": "Entregar una venta que queda por cobrar.",
        "reimprimir": "Volver a imprimir el ticket de una venta.",
    },
    "Mercancía y pedidos": {
        "remisiones": "Abrir Remisiones y entregar mercancía.",
        "entradas_compras": "Registrar compras a proveedores y entradas de mercancía.",
        "pedidos_web": "Ver y entregar los pedidos de la tienda en línea.",
    },
    "Control": {
        "editar_productos": "Crear productos y cambiar su precio, stock o datos.",
        "anular_editar": "Anular o corregir ventas, compras, remisiones y cotizaciones.",
        "ver_cierres": "Ver las cajas de todos, no solo la suya.",
    },
}

# Acciones que se anotan en la bitácora -> cómo se leen
ACCIONES = {
    "abrir_caja": "Abrió caja",
    "cerrar_caja": "Cerró caja",
    "forzar_cierre": "Forzó el cierre de una caja",
    "credito": "Vendió a crédito",
    "vender_sin_stock": "Vendió sin stock",
    "descuento": "Dio un descuento sobre el tope",
    "cambiar_precio": "Cambió precio o stock",
    "anular": "Anuló un documento",
    "editar_factura": "Editó un documento",
    "reimprimir": "Reimprimió un ticket",
    "cotizacion_convertida": "Vendió una cotización",
    "cotizacion_anulada": "Anuló una cotización",
    "cotizacion_anular_autorizada": "Anuló una cotización con clave",
    "cambiar_permisos": "Cambió permisos",
    "abrir_seccion": "Abrió una sección con clave",
    "clave_admin_fallida": "Falló la clave de administrador",
    "login_bloqueado": "Usuario bloqueado por claves falladas",
}


def nombre_accion(accion: str) -> str:
    return ACCIONES.get(accion) or accion.replace("_", " ").capitalize()


def _fecha(valor) -> str:
    return valor.strftime("%d/%m/%Y %H:%M") if hasattr(valor, "strftime") else str(valor or "-")


def _numero(valor) -> str:
    """Decimal de la base para un campo de texto: 1500.00 -> 1500."""
    return "" if valor is None else f"{float(valor):.2f}".removesuffix(".00")


def _principal(texto, icono, al_tocar, **opciones) -> ft.Button:
    """Botón de la acción principal de la sección."""
    return ft.Button(texto, icon=icono, on_click=al_tocar, height=40, **{
        "style": ft.ButtonStyle(
            bgcolor={ft.ControlState.DISABLED: BORDE, ft.ControlState.DEFAULT: AZUL},
            color={ft.ControlState.DISABLED: TINTA_SUAVE, ft.ControlState.DEFAULT: ft.Colors.WHITE}), **opciones})


def _icono(icono, texto, al_tocar, color=TINTA_SUAVE) -> ft.IconButton:
    return ft.IconButton(icono, tooltip=texto, icon_size=20, icon_color=color, on_click=lambda e: al_tocar())


def _seccion(titulo: str, ayuda: str, acciones: list, *cuerpo, **opciones) -> ft.Column:
    """Título y frase a la izquierda, acciones a la derecha, y debajo el contenido."""
    return ft.Column([
        ft.Row([ft.Column([ft.Text(titulo, size=20, weight=ft.FontWeight.BOLD, color=TINTA),
                           ft.Text(ayuda, size=13, color=TINTA_SUAVE)], spacing=0, expand=True),
                *acciones], spacing=8),
        *cuerpo], expand=True, spacing=12, **opciones)


def _tabla(*columnas: str, numericas=(), **opciones) -> ft.DataTable:
    return ft.DataTable(
        columns=[ft.DataColumn(ft.Text(c), numeric=c in numericas) for c in columnas], rows=[], expand=True,
        column_spacing=24, horizontal_lines=ft.BorderSide(1, BORDE),
        heading_text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE), **opciones)


def _marco(tabla: ft.DataTable, sin_datos: ft.Control) -> ft.Container:
    """Panel que ocupa el alto libre y se desplaza por dentro."""
    return panel(ft.Column([ft.Row([tabla]), sin_datos], scroll=ft.ScrollMode.AUTO), expand=True, padding=0)


def admin_panel_view(contexto: Contexto) -> Seccion:
    """contexto.admin es el administrador que autorizó entrar (o el propio usuario de la sesión)."""
    pagina = contexto.pagina
    admin = contexto.admin or contexto.usuario

    # Para elegir dónde guardar archivos; uno solo por página, no uno por cada login
    selector_archivos = next((s for s in pagina.services if isinstance(s, ft.FilePicker)), None)
    if selector_archivos is None:
        selector_archivos = ft.FilePicker()
        pagina.services.append(selector_archivos)

    actual = "inicio"

    def avisar_error(texto, error):
        print(f"{texto} {error}")
        mostrar_notificacion(pagina, texto, error=True)

    def formulario(titulo, controles, guardar):
        """Diálogo con campos; guardar() devuelve el aviso de éxito o lanza ValueError con lo que falta."""
        mensaje = ft.Text("", color=COLOR_BORRAR, size=13)

        def cerrar(e=None):
            dialogo.open = False
            pagina.update()

        def aceptar(e=None):
            if not dialogo.open:  # doble clic: ya se guardó
                return
            try:
                texto = guardar()
            except Exception as error:
                print(f"{titulo}: {error}")
                mensaje.value = str(error) if isinstance(error, ValueError) else "No fue posible guardar."
                pagina.update()
                return
            cerrar()
            recargar()
            mostrar_notificacion(pagina, texto)

        for control in controles:
            for campo in getattr(control, "controls", [control]):
                if isinstance(campo, ft.TextField) and not campo.multiline:
                    campo.on_submit = aceptar
        dialogo = ft.AlertDialog(
            modal=True, title=ft.Text(titulo, size=20, weight=ft.FontWeight.BOLD),
            content=ft.Column([*controles, mensaje], width=512, spacing=12, tight=True,
                              horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            actions=[ft.TextButton("Cancelar (Esc)", on_click=cerrar),
                     _principal("Guardar (Enter)", ft.Icons.CHECK, aceptar)],
            actions_alignment=ft.MainAxisAlignment.END)
        pagina.overlay.append(dialogo)
        dialogo.open = True
        pagina.update()

    def eliminar(que, accion):
        """Pide confirmación, ejecuta accion() y recarga; 'que' es p. ej. "el usuario 'ana'"."""
        def al_responder(si):
            if not si:
                return
            try:
                accion()
            except ValueError as error:
                mostrar_notificacion(pagina, str(error), error=True)
                return
            except Exception as error:
                avisar_error(f"No fue posible eliminar {que}.", error)
                return
            recargar()
            mostrar_notificacion(pagina, f"Se eliminó {que}.")

        confirmar(pagina, f"¿Eliminar {que}? Esta acción no se puede deshacer.", al_responder)

    # ================== INICIO ==================

    vista_inicio = ft.Container(expand=True)

    def cargar_inicio():
        stats = adminController.obtener_estadisticas()
        vista_inicio.content = tablero(stats, ver_stock_bajo) if stats else vacio(
            ft.Icons.CLOUD_OFF, "No se pudo leer la base de datos", "Revisa la conexión y recarga con F5.")

    def ver_stock_bajo():
        campo_buscar.value = ""
        solo_stock_bajo.value = True
        mostrar("productos")

    # ================== USUARIOS ==================

    tabla_usuarios = _tabla("Nombre", "Usuario", "Rol", "Estado", "Acciones")
    sin_usuarios = vacio(ft.Icons.CLOUD_OFF, "No se pudo leer la lista", "Revisa la conexión y recarga con F5.")

    def fila_usuario(u):
        bloqueado = u.get("bloqueado")
        es_el_mismo = u.get("id_usuario") == admin.get("id_usuario")
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(f"{u.get('nombre', '-')}{' (tú)' if es_el_mismo else ''}", weight=ft.FontWeight.W_600)),
            ft.DataCell(ft.Text(str(u.get("usuario", "-")))),
            ft.DataCell(ft.Text(str(u.get("rol", "-")))),
            ft.DataCell(etiqueta("Bloqueado", COLOR_BORRAR) if bloqueado else etiqueta("Activo", COLOR_COBRAR)),
            ft.DataCell(ft.Row([
                _icono(ft.Icons.EDIT_OUTLINED, "Editar", lambda: dialogo_usuario(u)),
                _icono(ft.Icons.KEY, "Cambiar contraseña", lambda: dialogo_password(u)),
                *([_icono(ft.Icons.LOCK_OPEN, "Desbloquear", lambda: desbloquear_usuario(u), AZUL)] if bloqueado else []),
                _icono(ft.Icons.DELETE_OUTLINE, "Eliminar", lambda: eliminar(
                    f"el usuario '{u.get('usuario', '')}'",
                    lambda: adminController.eliminar_usuario(u["id_usuario"], admin.get("id_usuario"))), COLOR_BORRAR),
            ], spacing=0, tight=True)),
        ])

    def cargar_usuarios():
        tabla_usuarios.rows = [fila_usuario(u) for u in adminController.listar_usuarios()]
        tabla_usuarios.visible = bool(tabla_usuarios.rows)
        sin_usuarios.visible = not tabla_usuarios.rows

    def desbloquear_usuario(u):
        try:
            adminController.desbloquear_usuario(u.get("usuario"))
        except Exception as error:
            avisar_error("No se pudo desbloquear al usuario.", error)
            return
        recargar()
        mostrar_notificacion(pagina, f"Usuario '{u.get('usuario')}' desbloqueado.")

    def dialogo_usuario(u=None):
        datos = u or {}
        nombre = ft.TextField(label="Nombre completo", value=str(datos.get("nombre", "")), autofocus=True)
        login = ft.TextField(label="Usuario para entrar", value=str(datos.get("usuario", "")))
        password = ft.TextField(label="Contraseña", password=True, can_reveal_password=True)
        rol = ft.Dropdown(label="Rol", width=512, value=str(datos.get("rol", "Facturador")),
                          options=[ft.dropdown.Option(r) for r in ROLES])

        def guardar():
            if u:
                adminController.actualizar_usuario(u["id_usuario"], nombre.value, login.value, rol.value,
                                                   admin.get("id_usuario"))
                return f"Usuario '{login.value}' actualizado."
            adminController.crear_usuario_admin(nombre.value, login.value, password.value, rol.value)
            return f"Usuario '{login.value}' creado."

        formulario("Editar usuario" if u else "Nuevo usuario",
                   [nombre, login, *([] if u else [password]), rol], guardar)

    def dialogo_password(u):
        nueva = ft.TextField(label="Nueva contraseña", password=True, can_reveal_password=True, autofocus=True)
        repetida = ft.TextField(label="Repetir contraseña", password=True, can_reveal_password=True)

        def guardar():
            adminController.cambiar_password(u["id_usuario"], nueva.value, repetida.value)
            return f"Contraseña de '{u.get('usuario', '')}' actualizada."

        formulario(f"Contraseña de {u.get('usuario', '')}", [nueva, repetida], guardar)

    vista_usuarios = _seccion(
        "Usuarios", "Quién entra al sistema y con qué rol.",
        [_principal("Nuevo usuario", ft.Icons.PERSON_ADD_OUTLINED, lambda e: dialogo_usuario())],
        _marco(tabla_usuarios, sin_usuarios))

    # ================== PRODUCTOS ==================

    campo_buscar = ft.TextField(hint_text="Código, nombre o categoría (Enter para buscar)", width=400, dense=True,
                                prefix_icon=ft.Icons.SEARCH, on_submit=lambda e: recargar())
    solo_stock_bajo = ft.Checkbox(label=f"Solo stock bajo ({UMBRAL_STOCK_BAJO} o menos)",
                                  on_change=lambda e: recargar())
    contador_productos = ft.Text("", size=13, color=TINTA_SUAVE)
    tabla_productos = _tabla("Código", "Nombre", "Categoría", "Precio", "Stock", "Estado", "Acciones",
                             numericas=("Precio", "Stock"))
    sin_productos = vacio(ft.Icons.SEARCH_OFF, "No hay productos para mostrar",
                          "Prueba con otra búsqueda o crea uno nuevo.")

    def es_activo(p):
        return str(p.get("estado", "")).strip().lower() == "activo"

    def fila_producto(p):
        stock = float(p.get("stock") or 0)
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(str(p.get("codigo", "-")))),
            ft.DataCell(ft.Container(ft.Text(str(p.get("nombre", "-")), max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                             weight=ft.FontWeight.W_600), width=300)),
            ft.DataCell(ft.Text(str(p.get("categoria") or "-"))),
            ft.DataCell(ft.Text(plata(p.get("precio")))),
            ft.DataCell(ft.Text(f"{stock:,.10g} {p.get('unidad') or ''}".strip(),
                                color=COLOR_BORRAR if stock <= 0 else None)),
            ft.DataCell(etiqueta("Activo", COLOR_COBRAR) if es_activo(p) else etiqueta("Inactivo")),
            ft.DataCell(ft.Row([
                _icono(ft.Icons.EDIT_OUTLINED, "Editar", lambda: dialogo_producto(p)),
                _icono(ft.Icons.DELETE_OUTLINE, "Eliminar", lambda: eliminar(
                    f"el producto '{p.get('nombre', '')}' ({p.get('codigo', '')})",
                    lambda: adminController.eliminar_producto(p["id_producto"])), COLOR_BORRAR),
            ], spacing=0, tight=True)),
        ])

    paginador_productos = Paginador(pagina, tabla_productos, fila_producto)

    def cargar_productos():
        productos = adminController.listar_productos(campo_buscar.value)
        if solo_stock_bajo.value:
            productos = [p for p in productos if es_activo(p) and float(p.get("stock") or 0) <= UMBRAL_STOCK_BAJO]
        paginador_productos.mostrar(productos)
        contador_productos.value = f"{len(productos):,} producto{'' if len(productos) == 1 else 's'}"
        tabla_productos.visible = bool(productos)
        sin_productos.visible = not productos

    def dialogo_producto(p=None):
        datos = p or {}

        def lista(label, opciones, valor):
            """Desplegable que siempre incluye el valor actual."""
            return ft.Dropdown(label=label, width=250, value=valor, menu_height=300,
                               options=[ft.dropdown.Option(o) for o in dict.fromkeys([*opciones, valor])])

        codigo = ft.TextField(label="Código", width=250, value=str(datos.get("codigo", "")), autofocus=True)
        estado = lista("Estado", ESTADOS_PRODUCTO, str(datos.get("estado") or "inactivo").strip().lower())
        nombre = ft.TextField(label="Nombre", value=str(datos.get("nombre", "")))
        categoria = lista("Categoría", listar_categorias(),
                          datos.get("categoria") or adminController.CATEGORIA_POR_DEFECTO)
        unidad = lista("Unidad", UNIDADES, datos.get("unidad") or adminController.UNIDAD_POR_DEFECTO)
        precio = ft.TextField(label="Precio", width=250, value=_numero(datos.get("precio")), prefix="$ ",
                              text_align=ft.TextAlign.RIGHT)
        stock = ft.TextField(label="Stock", width=250, value=_numero(datos.get("stock")),
                             text_align=ft.TextAlign.RIGHT)
        descripcion = ft.TextField(label="Descripción", value=str(datos.get("descripcion") or ""),
                                   multiline=True, min_lines=2, max_lines=3)

        def guardar():
            adminController.guardar_producto({
                "codigo": codigo.value, "nombre": nombre.value, "unidad": unidad.value, "categoria": categoria.value,
                "precio": precio.value, "stock": stock.value, "estado": estado.value, "descripcion": descripcion.value,
            }, p["id_producto"] if p else None)
            return f"Producto '{nombre.value}' {'actualizado' if p else 'creado'}."

        formulario("Editar producto" if p else "Nuevo producto", [
            ft.Row([codigo, estado], spacing=12), nombre, ft.Row([categoria, unidad], spacing=12),
            ft.Row([precio, stock], spacing=12), descripcion], guardar)

    vista_productos = _seccion(
        "Productos", "El catálogo que se vende en el mostrador y en la tienda.",
        [_principal("Nuevo producto", ft.Icons.ADD, lambda e: dialogo_producto())],
        ft.Row([campo_buscar, solo_stock_bajo, ft.Container(expand=True), contador_productos, paginador_productos.barra],
               spacing=12),
        _marco(tabla_productos, sin_productos))

    # ================== NEGOCIO ==================

    campos_negocio = {
        "nombre_negocio": ft.TextField(label="Nombre del negocio"),
        "nit": ft.TextField(label="NIT"),
        "direccion": ft.TextField(label="Dirección"),
        "telefono": ft.TextField(label="Teléfono"),
    }
    negocio_cargado = False
    logo_nuevo = None  # ruta del logo elegido; se copia al guardar
    vista_logo = ft.Image(src=logo_ui(), width=120, height=120, fit=ft.BoxFit.CONTAIN)

    def cargar_negocio():
        nonlocal logo_nuevo, negocio_cargado
        if not configModel.cargada():  # los valores por defecto no se pueden mostrar como si fueran los guardados
            raise ConnectionError("sin conexión a la base de datos")
        guardado = configModel.todas()
        for clave, campo in campos_negocio.items():
            campo.value = guardado[clave]
        logo_nuevo, negocio_cargado = None, True
        vista_logo.src = logo_ui()

    async def elegir_logo(e):
        nonlocal logo_nuevo
        archivos = await selector_archivos.pick_files(dialog_title="Elegir logo", file_type=ft.FilePickerFileType.IMAGE)
        if archivos:
            logo_nuevo = vista_logo.src = archivos[0].path
            pagina.update()

    def guardar_negocio(e=None):
        if not negocio_cargado:  # con los campos vacíos se borrarían los datos guardados
            mostrar_notificacion(pagina, "No se leyeron los datos. Toca Recargar (F5) y vuelve a intentar.", error=True)
            return
        valores = {clave: campo.value.strip() for clave, campo in campos_negocio.items()}
        if not valores["nombre_negocio"]:
            mostrar_notificacion(pagina, "El nombre del negocio es obligatorio.", error=True)
            return
        try:
            if logo_nuevo:
                destino = ruta_logo_guardado()
                if not (os.path.exists(destino) and os.path.samefile(logo_nuevo, destino)):
                    shutil.copyfile(logo_nuevo, destino)
                valores["logo"] = "assets/logo_negocio.png"
            configModel.guardar(valores)
        except Exception as error:
            avisar_error("No se pudo guardar los datos del negocio.", error)
            return
        pagina.title = titulo_ventana()
        cargar_negocio()
        mostrar_notificacion(pagina, "Datos del negocio guardados.")

    vista_negocio = _seccion(
        "Negocio", "Estos datos salen en los tickets y en los PDF.",
        [_principal("Guardar", ft.Icons.CHECK, guardar_negocio)],
        panel(ft.Row([
            ft.Column([ft.Container(height=1), *campos_negocio.values()], spacing=12, expand=3,
                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            ft.Column([ft.Container(vista_logo, padding=12, border=ft.Border.all(1, BORDE), border_radius=RADIO),
                       ft.OutlinedButton("Elegir logo", icon=ft.Icons.IMAGE_OUTLINED, on_click=elegir_logo)],
                      spacing=12, expand=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=24, vertical_alignment=ft.CrossAxisAlignment.START)),
        scroll=ft.ScrollMode.AUTO)

    # ================== IMPRESIÓN ==================

    impresion = Impresion(pagina, mostrar_notificacion)
    vista_impresion = _seccion(
        "Impresión", "Elige la impresora y cómo sale el ticket.",
        [ft.OutlinedButton("Imprimir prueba", icon=ft.Icons.PRINT_OUTLINED, height=40, on_click=impresion.probar),
         _principal("Guardar", ft.Icons.CHECK, impresion.guardar)],
        impresion.contenido)

    # ================== PERMISOS ==================

    facturadores = {}  # id (texto) -> usuario
    lista_facturadores = ft.Dropdown(label="Facturador", width=300)
    ayuda_facturadores = ft.Text("", size=13, color=TINTA_SUAVE)
    casillas = {p: ft.Checkbox(label=CATALOGO[p], value=p == "vender", disabled=True,
                               label_style=ft.TextStyle(size=15, weight=ft.FontWeight.W_600))
                for grupo in GRUPOS_PERMISOS.values() for p in grupo}
    campo_tope = ft.TextField(label="Tope", suffix="%", width=110, value="0", dense=True, disabled=True,
                              text_align=ft.TextAlign.RIGHT)

    def habilitar_permisos():
        """Sin un facturador elegido no hay nada que marcar."""
        elegido = lista_facturadores.value in facturadores
        for permiso, casilla in casillas.items():
            casilla.disabled = permiso == "vender" or not elegido
        campo_tope.disabled = boton_permisos.disabled = not elegido
        ayuda_facturadores.value = ("" if elegido else "Elige a quién le vas a cambiar los permisos." if facturadores
                                    else "No hay facturadores. Crea uno en Usuarios.")

    def cargar_facturadores():
        facturadores.clear()
        facturadores.update({str(u["id_usuario"]): u for u in adminController.listar_usuarios()
                             if u.get("rol") == "Facturador"})
        lista_facturadores.options = [ft.dropdown.Option(key=k, text=u["nombre"]) for k, u in facturadores.items()]
        if lista_facturadores.value not in facturadores:
            lista_facturadores.value = None
        habilitar_permisos()

    def mostrar_permisos_de(e=None):
        """Marca las casillas con los permisos guardados del facturador elegido."""
        if lista_facturadores.value not in facturadores:
            return
        try:
            actuales = permisosModel.cargar(int(lista_facturadores.value))
        except Exception as error:
            lista_facturadores.value = None  # con las casillas de otro se guardarían permisos equivocados
            habilitar_permisos()
            avisar_error("No se pudieron cargar los permisos.", error)
            return
        for permiso, casilla in casillas.items():
            casilla.value = permiso == "vender" or permiso in actuales
        campo_tope.value = _numero(actuales.get("descuentos") or 0)
        habilitar_permisos()
        pagina.update()

    lista_facturadores.on_select = mostrar_permisos_de

    def guardar_permisos(e=None):
        try:
            tope = float(campo_tope.value.replace(",", ".") or 0)
        except ValueError:
            mostrar_notificacion(pagina, "El tope debe ser un número.", error=True)
            return
        permisos = {p: (tope if p == "descuentos" else None) for p, c in casillas.items() if c.value}
        try:
            adminController.guardar_permisos(admin, int(lista_facturadores.value), permisos)
        except ValueError as error:
            mostrar_notificacion(pagina, str(error), error=True)
            return
        except Exception as error:
            avisar_error("No se pudieron guardar los permisos.", error)
            return
        mostrar_notificacion(pagina, f"Permisos de {facturadores[lista_facturadores.value]['nombre']} guardados.")

    boton_permisos = _principal("Guardar", ft.Icons.CHECK, guardar_permisos, disabled=True)

    def grupo_permisos(titulo, permisos):
        filas = [ft.Text(titulo, size=15, weight=ft.FontWeight.BOLD, color=TINTA)]
        for permiso, explicacion in permisos.items():
            detalle = [ft.Text(explicacion, size=13, color=TINTA_SUAVE)]
            if permiso == "descuentos":
                detalle.append(campo_tope)
            filas.append(ft.Column([casillas[permiso], ft.Container(ft.Column(detalle, spacing=8),
                                                                    padding=ft.Padding.only(left=40))], spacing=0))
        return panel(ft.Column(filas, spacing=12), expand=True)

    vista_permisos = _seccion(
        "Permisos", "Lo que cada facturador hace sin pedir la clave de un administrador.", [boton_permisos],
        ft.Row([lista_facturadores, ayuda_facturadores], spacing=12),
        ft.Row([grupo_permisos(t, p) for t, p in GRUPOS_PERMISOS.items()], spacing=16,
               vertical_alignment=ft.CrossAxisAlignment.START),
        scroll=ft.ScrollMode.AUTO)

    # ================== BITÁCORA ==================

    filtro_desde = ft.TextField(label="Desde", hint_text="AAAA-MM-DD", width=170, dense=True, on_submit=lambda e: recargar())
    filtro_hasta = ft.TextField(label="Hasta", hint_text="AAAA-MM-DD", width=170, dense=True, on_submit=lambda e: recargar())
    filtro_usuario = ft.Dropdown(label="Usuario", width=180, dense=True, on_select=lambda e: recargar())
    filtro_accion = ft.Dropdown(label="Acción", width=240, dense=True, menu_height=400, on_select=lambda e: recargar())
    tabla_bitacora = _tabla("Fecha", "Usuario", "Acción", "Detalle", "Autorizó", "Motivo",
                            data_row_min_height=48, data_row_max_height=float("inf"))
    sin_bitacora = vacio(ft.Icons.HISTORY, "Nada anotado con estos filtros",
                         "Aquí quedan las anulaciones, los descuentos y las demás acciones delicadas.")
    filas_bitacora = []  # todas las del filtro, no solo la página visible: son las que se exportan

    def fila_bitacora(f):
        textos = (_fecha(f["fecha"]), f.get("nombre_usuario") or "-", nombre_accion(f["accion"]),
                  f.get("detalle") or "", f.get("nombre_autoriza") or "", f.get("motivo") or "")
        return ft.DataRow(cells=[ft.DataCell(ft.Text(t)) for t in textos])

    paginador_bitacora = Paginador(pagina, tabla_bitacora, fila_bitacora)

    def cargar_bitacora():
        try:
            filas = bitacoraModel.listar(
                filtro_desde.value.strip() or None, filtro_hasta.value.strip() or None,
                int(filtro_usuario.value) if filtro_usuario.value else None, filtro_accion.value or None)
            usuarios = adminController.listar_usuarios()
        except Exception as error:
            avisar_error("No se pudo cargar la bitácora (revisa las fechas AAAA-MM-DD).", error)
            return
        filas_bitacora[:] = filas
        paginador_bitacora.mostrar(filas)
        tabla_bitacora.visible = bool(filas)
        sin_bitacora.visible = not filas
        filtro_usuario.options = [ft.dropdown.Option(key="", text="Todos")] + [
            ft.dropdown.Option(key=str(u["id_usuario"]), text=u["nombre"]) for u in usuarios]
        acciones = {*ACCIONES, *(f["accion"] for f in filas)}
        filtro_accion.options = [ft.dropdown.Option(key="", text="Todas")] + [
            ft.dropdown.Option(key=a, text=nombre_accion(a)) for a in sorted(acciones, key=nombre_accion)]

    async def exportar_bitacora(e):
        destino = await selector_archivos.save_file(
            dialog_title="Guardar bitácora",
            file_name=f"bitacora_{datetime.now():%Y%m%d_%H%M%S}.xlsx",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["xlsx"],
        )
        if not destino:
            return
        try:
            exportarBitacora.exportar([{**f, "accion": nombre_accion(f["accion"])} for f in filas_bitacora], destino)
        except Exception as error:
            avisar_error("No se pudo exportar la bitácora.", error)
            return
        mostrar_notificacion(pagina, f"Bitácora guardada en: {destino}")

    vista_bitacora = _seccion(
        "Bitácora", "Quién hizo qué y quién lo autorizó. Muestra las últimas 500 acciones del filtro.",
        [ft.OutlinedButton("Exportar a Excel", icon=ft.Icons.SAVE_ALT, height=40, on_click=exportar_bitacora)],
        ft.Row([filtro_desde, filtro_hasta, filtro_usuario, filtro_accion,
                ft.IconButton(ft.Icons.SEARCH, tooltip="Buscar (Enter)", on_click=lambda e: recargar()),
                ft.Container(expand=True), paginador_bitacora.barra], spacing=8),
        _marco(tabla_bitacora, sin_bitacora))

    # ================== RESPALDO ==================

    async def generar_respaldo(e):
        """Pide dónde guardar y genera el respaldo .sql de la base de datos."""
        destino = await selector_archivos.save_file(
            dialog_title="Guardar respaldo de la base de datos",
            file_name=f"respaldo_{DB_NAME}_{datetime.now():%Y%m%d_%H%M%S}.sql",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["sql"],
        )
        if not destino:
            return
        try:
            adminController.generar_respaldo(destino)
        except ValueError as error:
            mostrar_notificacion(pagina, str(error), error=True)
            return
        except Exception as error:
            avisar_error("No se pudo generar el respaldo.", error)
            return
        mostrar_notificacion(pagina, f"Respaldo guardado en: {destino}")

    vista_respaldo = _seccion(
        "Respaldo", "Una copia de todo el sistema en un archivo .sql.",
        [_principal("Generar respaldo", ft.Icons.SAVE_ALT, generar_respaldo)],
        panel(ft.Column([
            ft.Text("Guarda la copia fuera de este computador, por ejemplo en una memoria USB.", size=15, color=TINTA),
            ft.Text("Se restaura con phpMyAdmin o la consola de MySQL. Necesita mysqldump, que viene con MySQL, "
                    "Laragon o XAMPP.", size=13, color=TINTA_SUAVE),
            ft.Divider(height=1, color=BORDE),
            *[ft.Row([ft.Container(ft.Text(nombre, size=13, color=TINTA_SUAVE), width=120), ft.Text(valor, color=TINTA)])
              for nombre, valor in (("Base de datos", DB_NAME), ("Servidor", f"{DB_HOST}:{DB_PORT}"), ("Usuario", DB_USER))],
        ], spacing=12)))

    # ================== NAVEGACIÓN ==================

    vistas = {"inicio": vista_inicio, "usuarios": vista_usuarios, "productos": vista_productos,
              "negocio": vista_negocio, "impresion": vista_impresion, "permisos": vista_permisos, "bitacora": vista_bitacora,
              "respaldo": vista_respaldo}
    cargadores = {"inicio": cargar_inicio, "usuarios": cargar_usuarios, "productos": cargar_productos,
                  "negocio": cargar_negocio, "impresion": impresion.cargar, "permisos": cargar_facturadores, "bitacora": cargar_bitacora}
    pestanas = {clave: ft.Container(ft.TextButton(texto, icon=icono, on_click=lambda e, c=clave: mostrar(c)))
                for clave, (texto, icono) in SECCIONES.items()}
    cuerpo = ft.Container(expand=True)

    def recargar():
        """Vuelve a leer los datos de la sección visible (respaldo no tiene)."""
        try:
            if actual in cargadores:
                cargadores[actual]()
        except Exception as error:
            avisar_error(f"No se pudo cargar {SECCIONES[actual][0]}.", error)
        pagina.update()

    def mostrar(clave):
        nonlocal actual
        actual = clave
        cuerpo.content = vistas[clave]
        for c, pestana in pestanas.items():
            activa = c == clave
            pestana.border = ft.Border.only(bottom=ft.BorderSide(3, AZUL if activa else ft.Colors.TRANSPARENT))
            pestana.content.style = ft.ButtonStyle(
                color=AZUL if activa else TINTA_SUAVE, bgcolor=AZUL_SUAVE if activa else None,
                text_style=ft.TextStyle(size=14, weight=ft.FontWeight.BOLD if activa else ft.FontWeight.W_500))
        if clave == "negocio" and negocio_cargado:
            pagina.update()  # releer borraría lo que se esté escribiendo
        else:
            recargar()

    def teclado(e: ft.KeyboardEvent) -> bool:
        """F5 recarga la sección visible."""
        if e.key == "F5":
            recargar()
            return True
        return False

    navegacion = ft.Container(
        ft.Row([*pestanas.values(), ft.Container(expand=True),
                ft.TextButton("Recargar (F5)", icon=ft.Icons.REFRESH, on_click=lambda e: recargar())], spacing=4),
        border=ft.Border.only(bottom=ft.BorderSide(1, BORDE)))

    return Seccion(contenido=ft.Column([navegacion, cuerpo], expand=True, spacing=16),
                   al_teclado=teclado, al_mostrar=lambda: mostrar(actual))
