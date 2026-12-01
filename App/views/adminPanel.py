"""
Vista del Panel de Administración del sistema POS.

Es el módulo exclusivo del administrador para administrar la aplicación.
Se abre desde la pantalla de bienvenida mediante el botón "Administración",
que solicita la contraseña de un administrador antes de mostrar el panel.

El panel tiene 7 secciones (incluye Permisos por facturador y Bitácora con Excel):
  - 📊 Indicadores: ventas/compras del día, productos, stock bajo,
    clientes, proveedores, usuarios y últimas ventas.
  - 👥 Usuarios: crear, editar (nombre/login/rol), cambiar contraseña y
    eliminar usuarios del sistema.
  - 📦 Productos: catálogo completo con búsqueda, alta, edición y baja.
  - 🏪 Negocio: nombre, NIT, dirección, teléfono y logo (ticket y PDF).
  - 💾 Respaldo: genera un archivo .sql de la base de datos con mysqldump.

Atajos de teclado:
    F5     -> Recarga los datos de la sección actual.
    Esc cierra el diálogo abierto desde la carcasa (ui/shell.py).
"""

import flet as ft
from datetime import datetime

import os
import shutil

from controllers import adminController
from models import bitacoraModel, configModel, permisosModel
from database.bd import DB_HOST, DB_NAME, DB_PORT, DB_USER
from utils.confirmacion import confirmar_view
from utils import exportarBitacora
from utils.permisos import CATALOGO
from utils.marca import CARPETA_APP, logo_ui, titulo_ventana
from utils.notificaciones import mostrar_notificacion
from ui.shell import Seccion, Contexto

# =========================================================
# OPCIONES FIJAS DEL PANEL
# =========================================================
# Categorías, unidades y empresas de los formularios son listas fijas,
# iguales a las del formulario de productos (utils/crearP_C.py).

ROLES = ["Admin", "Administrador", "Facturador"]
ESTADOS_PRODUCTO = ["activo", "inactivo"]


# =========================================================
# PANEL DE ADMINISTRACIÓN
# =========================================================

def admin_panel_view(contexto: Contexto) -> Seccion:
    """
    Renderiza el panel completo de administración con sus 4 secciones.

    Parámetros:
        contexto -> Página, usuario y navegación de la carcasa; contexto.admin es
                    el administrador autenticado (id_usuario, nombre, usuario, rol).
    """
    pagina = contexto.pagina
    admin = contexto.admin or contexto.usuario

    # FilePicker: necesario para elegir dónde guardar el respaldo .sql
    selector_archivos = next((s for s in pagina.services if isinstance(s, ft.FilePicker)), None)
    if selector_archivos is None:  # uno solo por página, no uno por cada login
        selector_archivos = ft.FilePicker()
        pagina.services.append(selector_archivos)

    # Sección actualmente visible (se usa para F5 y para resaltar el botón)
    seccion_actual = {"valor": "indicadores"}

    # ================== FUNCIONES GENERALES ==================

    def money(valor):
        """Formatea un número como moneda sin decimales innecesarios."""
        valor = float(valor or 0)
        return f"${valor:,.2f}" if not valor.is_integer() else f"${valor:,.0f}"

    def formatear_fecha(valor):
        """Convierte una fecha de la BD en texto legible (dd/mm/aaaa hh:mm)."""
        try:
            return valor.strftime("%d/%m/%Y %H:%M")
        except AttributeError:
            return str(valor or "-")

    def preparar_dialogo(dialogo):
        """
        Prepara un AlertDialog para abrirse/cerrarse desde el panel.

        Retorna (abrir, cerrar): funciones para mostrar y cerrar el diálogo
        (Esc lo cierra desde la carcasa).
        """
        estado = {"cerrado": False}

        def cerrar(e=None):
            """Cierra el diálogo y restaura el teclado del panel."""
            if estado["cerrado"]:
                return
            estado["cerrado"] = True
            dialogo.open = False
            pagina.update()

        def abrir(e=None):
            """Muestra el diálogo sobre el panel."""
            pagina.overlay.append(dialogo)
            dialogo.open = True
            pagina.update()

        return abrir, cerrar

    def crear_tarjeta(valor, etiqueta, color_valor=ft.Colors.BLACK):
        """Crea una tarjeta de indicador (valor grande + etiqueta)."""
        return ft.Container(
            width=210,
            padding=15,
            border_radius=12,
            bgcolor=ft.Colors.WHITE,
            shadow=ft.BoxShadow(
                blur_radius=8,
                spread_radius=1,
                color=ft.Colors.BLACK_12
            ),
            content=ft.Column(
                [
                    ft.Text(valor, size=24, weight="bold", color=color_valor),
                    ft.Text(etiqueta, size=13, color=ft.Colors.BLACK_54),
                ],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            ),
        )

    def botones_tabla(items):
        """Crea la fila de acciones (Editar / Eliminar) de una fila de tabla."""
        return ft.Row(
            [ft.TextButton(texto, on_click=accion) for texto, accion in items],
            spacing=2,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    # ================== SECCIÓN: INDICADORES ==================

    fila_tarjetas = ft.Column(spacing=12)
    tabla_ventas = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("#")),
            ft.DataColumn(ft.Text("Fecha")),
            ft.DataColumn(ft.Text("Cliente")),
            ft.DataColumn(ft.Text("Método de pago")),
            ft.DataColumn(ft.Text("Total")),
            ft.DataColumn(ft.Text("Estado")),
            ft.DataColumn(ft.Text("Usuario")),
        ],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=10,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )

    def cargar_indicadores():
        """Consulta los indicadores del sistema y pinta tarjetas y últimas ventas."""
        stats = adminController.obtener_estadisticas()
        if not stats:
            mostrar_notificacion(pagina, "No se pudieron cargar los indicadores.", error=True)
            return

        # -------- Tarjetas (en filas de 4) --------
        tarjetas = [
            crear_tarjeta(str(stats.get("ventas_hoy", 0)), "Ventas de hoy", ft.Colors.GREEN_900),
            crear_tarjeta(str(stats.get("pedidos_web_hoy", 0)), f"Pedidos web entregados · {money(stats.get('pedidos_web_total_hoy', 0))}", ft.Colors.GREEN_900),
            crear_tarjeta(str(stats.get("compras_hoy", 0)), f"Compras de hoy · {money(stats.get('compras_total_hoy', 0))}", ft.Colors.BLUE_900),
            crear_tarjeta(str(stats.get("remisiones_hoy", 0)), "Remisiones de hoy", ft.Colors.BLUE_900),
            crear_tarjeta(str(stats.get("productos_total", 0)), f"Productos ({stats.get('productos_activos', 0)} activos)", ft.Colors.BLACK),
            crear_tarjeta(str(stats.get("productos_stock_bajo", 0)), "Productos con stock bajo", ft.Colors.RED_900),
            crear_tarjeta(str(stats.get("clientes", 0)), "Clientes registrados", ft.Colors.BLACK),
            crear_tarjeta(str(stats.get("proveedores", 0)), "Proveedores registrados", ft.Colors.BLACK),
            crear_tarjeta(str(stats.get("usuarios_total", 0)), f"Usuarios ({stats.get('usuarios_admin', 0)} admin · {stats.get('usuarios_facturador', 0)} facturadores)", ft.Colors.BLACK),
        ]

        fila_tarjetas.controls.clear()
        for inicio_fila in range(0, len(tarjetas), 4):
            fila_tarjetas.controls.append(
                ft.Row(tarjetas[inicio_fila:inicio_fila + 4], spacing=12)
            )

        # -------- Últimas ventas --------
        tabla_ventas.rows.clear()
        for venta in stats.get("ultimas_ventas", []):
            estado = str(venta.get("estado", "")).upper()
            color_estado = ft.Colors.GREEN if estado == "ACTIVA" else ft.Colors.RED
            tabla_ventas.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(venta.get("id_venta", "-")))),
                        ft.DataCell(ft.Text(formatear_fecha(venta.get("fecha")))),
                        ft.DataCell(ft.Text(str(venta.get("cliente", "-")))),
                        ft.DataCell(ft.Text(str(venta.get("metodo_pago", "-")))),
                        ft.DataCell(ft.Text(money(venta.get("total")), weight="bold")),
                        ft.DataCell(ft.Text(estado, color=color_estado)),
                        ft.DataCell(ft.Text(str(venta.get("usuario", "-")))),
                    ]
                )
            )

        pagina.update()

    # ================== SECCIÓN: USUARIOS ==================

    contador_usuarios = ft.Text("", size=15, weight="bold")

    tabla_usuarios = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("ID")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Login")),
            ft.DataColumn(ft.Text("Rol")),
            ft.DataColumn(ft.Text("Bloqueado")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=10,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )

    def cargar_usuarios():
        """Consulta los usuarios y pinta una fila por cada uno."""
        usuarios = adminController.listar_usuarios()
        contador_usuarios.value = f"Usuarios registrados: {len(usuarios)}"
        tabla_usuarios.rows.clear()

        for u in usuarios:
            es_fila_actual = u.get("id_usuario") == admin.get("id_usuario")
            tabla_usuarios.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(u.get("id_usuario", "-")))),
                        ft.DataCell(ft.Text(str(u.get("nombre", "-")) + (" (tú)" if es_fila_actual else ""))),
                        ft.DataCell(ft.Text(str(u.get("usuario", "-")))),
                        ft.DataCell(ft.Text(str(u.get("rol", "-")), weight="bold")),
                        ft.DataCell(ft.Text("Sí" if u.get("bloqueado") else "No")),
                        ft.DataCell(
                            botones_tabla([
                                ("✏️ Editar", lambda e, u=u: dialogo_usuario(u)),
                                ("🔑 Contraseña", lambda e, u=u: dialogo_password(u)),
                                *([("🔓 Desbloquear", lambda e, u=u: desbloquear_usuario(u))]
                                  if u.get("bloqueado") else []),
                                ("🗑️ Eliminar", lambda e, u=u: eliminar_usuario(u)),
                            ])
                        ),
                    ]
                )
            )
        pagina.update()

    def desbloquear_usuario(u):
        try:
            adminController.desbloquear_usuario(u.get("usuario"))
        except Exception as error:
            print(f"Error al desbloquear: {error}")
            mostrar_notificacion(pagina, "No se pudo desbloquear al usuario.", error=True)
            return
        cargar_usuarios()
        mostrar_notificacion(pagina, f"Usuario '{u.get('usuario')}' desbloqueado.")

    def dialogo_usuario(u=None):
        """Abre el diálogo para crear un usuario o editar uno existente."""
        es_edicion = u is not None
        datos = u or {}

        campo_nombre = ft.TextField(label="Nombre completo", width=320, value=str(datos.get("nombre", "")), autofocus=True)
        campo_login = ft.TextField(label="Usuario (login)", width=320, value=str(datos.get("usuario", "")))
        campo_password = ft.TextField(label="Contraseña", password=True, can_reveal_password=True, width=320)
        campo_rol = ft.Dropdown(
            label="Rol",
            width=320,
            value=str(datos.get("rol", "Admin")),
            options=[ft.dropdown.Option(r) for r in ROLES],
        )
        mensaje = ft.Text("", color=ft.Colors.RED, size=12)

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar usuario" if es_edicion else "Nuevo usuario", weight="bold"),
            content=ft.Column(
                [
                    campo_nombre,
                    campo_login,
                    *([] if es_edicion else [campo_password]),
                    campo_rol,
                    mensaje,
                ],
                width=340,
                spacing=12,
                tight=True,
            ),
        )
        abrir, cerrar = preparar_dialogo(dialogo)

        def guardar(e=None):
            """Valida y guarda los cambios del usuario."""
            try:
                if es_edicion:
                    adminController.actualizar_usuario(
                        u["id_usuario"],
                        campo_nombre.value,
                        campo_login.value,
                        campo_rol.value,
                        admin.get("id_usuario"),
                    )
                    texto = f"Usuario '{campo_login.value}' actualizado."
                else:
                    adminController.crear_usuario_admin(
                        campo_nombre.value,
                        campo_login.value,
                        campo_password.value,
                        campo_rol.value,
                    )
                    texto = f"Usuario '{campo_login.value}' creado."
            except ValueError as error:
                mensaje.value = str(error)
                pagina.update()
                return
            except Exception as error:
                print(f"Error al guardar usuario: {error}")
                mensaje.value = "No fue posible guardar el usuario."
                pagina.update()
                return

            cerrar()
            mostrar_notificacion(pagina, texto)
            cargar_usuarios()

        dialogo.actions = [
            ft.TextButton("Cancelar [Esc]", on_click=cerrar),
            ft.Button("Guardar", bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE, on_click=guardar),
        ]
        dialogo.actions_alignment = ft.MainAxisAlignment.END
        abrir()

    def dialogo_password(u):
        """Abre el diálogo para cambiar la contraseña de un usuario."""
        campo_password = ft.TextField(label="Nueva contraseña", password=True, can_reveal_password=True, width=320, autofocus=True)
        campo_confirmacion = ft.TextField(label="Repetir contraseña", password=True, can_reveal_password=True, width=320)
        mensaje = ft.Text("", color=ft.Colors.RED, size=12)

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Contraseña de {u.get('usuario', '')}", weight="bold"),
            content=ft.Column(
                [campo_password, campo_confirmacion, mensaje],
                width=340,
                spacing=12,
                tight=True,
            ),
        )
        abrir, cerrar = preparar_dialogo(dialogo)

        def guardar(e=None):
            """Valida y guarda la nueva contraseña."""
            try:
                adminController.cambiar_password(
                    u["id_usuario"], campo_password.value, campo_confirmacion.value
                )
            except ValueError as error:
                mensaje.value = str(error)
                pagina.update()
                return
            except Exception as error:
                print(f"Error al cambiar contraseña: {error}")
                mensaje.value = "No fue posible cambiar la contraseña."
                pagina.update()
                return

            cerrar()
            mostrar_notificacion(pagina, f"Contraseña de '{u.get('usuario', '')}' actualizada.")

        dialogo.actions = [
            ft.TextButton("Cancelar [Esc]", on_click=cerrar),
            ft.Button("Guardar", bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE, on_click=guardar),
        ]
        dialogo.actions_alignment = ft.MainAxisAlignment.END
        abrir()

    def eliminar_usuario(u):
        """Pide confirmación y elimina al usuario seleccionado."""
        def al_confirmar(confirmado):
            if not confirmado:
                return
            try:
                adminController.eliminar_usuario(u["id_usuario"], admin.get("id_usuario"))
                mostrar_notificacion(pagina, f"Usuario '{u.get('usuario', '')}' eliminado.")
                cargar_usuarios()
            except ValueError as error:
                mostrar_notificacion(pagina, str(error), error=True)
            except Exception as error:
                print(f"Error al eliminar usuario: {error}")
                mostrar_notificacion(pagina, "No fue posible eliminar el usuario.", error=True)

        dialogo = confirmar_view(
            pagina,
            f"¿Eliminar el usuario '{u.get('usuario', '')}'? Esta acción no se puede deshacer.",
            al_confirmar,
        )
        pagina.overlay.append(dialogo)
        dialogo.open = True
        pagina.update()

    # ================== SECCIÓN: PRODUCTOS ==================

    contador_productos = ft.Text("", size=15, weight="bold")
    campo_buscar = ft.TextField(
        label="Buscar por código, nombre o categoría",
        width=350,
        on_submit=lambda e: cargar_productos(),
    )

    tabla_productos = ft.DataTable(
        columns=[
            ft.DataColumn(ft.Text("Código")),
            ft.DataColumn(ft.Text("Nombre")),
            ft.DataColumn(ft.Text("Categoría")),
            ft.DataColumn(ft.Text("Unidad")),
            ft.DataColumn(ft.Text("Precio")),
            ft.DataColumn(ft.Text("Stock")),
            ft.DataColumn(ft.Text("Estado")),
            ft.DataColumn(ft.Text("Acciones")),
        ],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=10,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )

    def cargar_productos():
        """Consulta el catálogo (con el filtro activo) y pinta las filas."""
        productos = adminController.listar_productos(campo_buscar.value)
        contador_productos.value = f"Productos: {len(productos)}"
        tabla_productos.rows.clear()

        for p in productos:
            activo = str(p.get("estado", "")).strip().lower() == "activo"
            tabla_productos.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(p.get("codigo", "-")))),
                        ft.DataCell(ft.Text(str(p.get("nombre", "-")))),
                        ft.DataCell(ft.Text(str(p.get("categoria", "-")))),
                        ft.DataCell(ft.Text(str(p.get("unidad", "-")))),
                        ft.DataCell(ft.Text(money(p.get("precio")))),
                        ft.DataCell(ft.Text(str(int(float(p.get("stock", 0) or 0))))),
                        ft.DataCell(
                            ft.Text(
                                "Activo" if activo else "Inactivo",
                                color=ft.Colors.GREEN if activo else ft.Colors.RED,
                                weight="bold",
                            )
                        ),
                        ft.DataCell(
                            botones_tabla([
                                ("✏️ Editar", lambda e, p=p: dialogo_producto(p)),
                                ("🗑️ Eliminar", lambda e, p=p: eliminar_producto(p)),
                            ])
                        ),
                    ]
                )
            )
        pagina.update()

    def opciones_con_valor(opciones, valor):
        """Devuelve las opciones garantizando que el valor actual esté incluido."""
        valor = str(valor or "").strip()
        if valor and valor not in opciones:
            return [valor] + list(opciones)
        return list(opciones)

    def dialogo_producto(p=None):
        """Abre el diálogo para crear un producto o editar uno existente."""
        es_edicion = p is not None
        datos = p or {}

        campo_codigo = ft.TextField(label="Código", width=320, value=str(datos.get("codigo", "")), autofocus=True)
        campo_nombre = ft.TextField(label="Nombre", width=320, value=str(datos.get("nombre", "")))
        # Opciones de los desplegables (las mismas del formulario de productos)
        opciones_unidad = ["UND", "Kg", "Gr", "Lt"]
        opciones_lugar = ["SenaEmpresa", "Campesena"]
        opciones_categoria = [
            "Abonos y Sustratos",
            "Frutas y Hortalizas",
            "Cereales, Granos y Forrajes",
            "Material Vegetal y Flores",
            "Embutidos y Cárnicos",
            "Bebidas y Refrescos",
            "Salsas y Conservas",
            "Lácteos y Derivados",
            "Repostería, Dulces y Licores",
            "Pecuario y Acuícola",
        ]

        campo_unidad = ft.Dropdown(
            label="Unidad",
            width=320,
            value=str(datos.get("unidad") or opciones_unidad[0]),
            options=[ft.dropdown.Option(o) for o in opciones_con_valor(opciones_unidad, datos.get("unidad"))],
        )
        campo_lugar = ft.Dropdown(
            label="¿De dónde viene?",
            width=320,
            value=str(datos.get("lugar") or opciones_lugar[0]),
            options=[ft.dropdown.Option(o) for o in opciones_con_valor(opciones_lugar, datos.get("lugar"))],
        )
        campo_categoria = ft.Dropdown(
            label="Categoría",
            width=320,
            value=str(datos.get("categoria") or opciones_categoria[0]),
            options=[ft.dropdown.Option(o) for o in opciones_con_valor(opciones_categoria, datos.get("categoria"))],
        )
        campo_precio = ft.TextField(label="Precio", width=320, value=str(datos.get("precio", "")), keyboard_type=ft.KeyboardType.NUMBER)
        campo_stock = ft.TextField(label="Stock", width=320, value=str(datos.get("stock", "")), keyboard_type=ft.KeyboardType.NUMBER)
        campo_estado = ft.Dropdown(
            label="Estado",
            width=320,
            value=str(datos.get("estado", "inactivo")).strip().lower(),
            options=[ft.dropdown.Option(o) for o in opciones_con_valor(ESTADOS_PRODUCTO, str(datos.get("estado", "")).strip().lower())],
        )
        campo_descripcion = ft.TextField(
            label="Descripción",
            width=320,
            value=str(datos.get("descripcion") or ""),
            multiline=True,
            min_lines=2,
            max_lines=3,
        )
        mensaje = ft.Text("", color=ft.Colors.RED, size=12)

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Editar producto" if es_edicion else "Nuevo producto", weight="bold"),
            content=ft.Column(
                [
                    campo_codigo,
                    campo_nombre,
                    campo_unidad,
                    campo_lugar,
                    campo_categoria,
                    campo_precio,
                    campo_stock,
                    campo_estado,
                    campo_descripcion,
                    mensaje,
                ],
                width=340,
                height=520,
                spacing=10,
                tight=True,
                scroll=ft.ScrollMode.AUTO,
            ),
        )
        abrir, cerrar = preparar_dialogo(dialogo)

        def guardar(e=None):
            """Valida y guarda los datos del producto."""
            nuevos_datos = {
                "codigo": campo_codigo.value,
                "nombre": campo_nombre.value,
                "unidad": campo_unidad.value,
                "lugar": campo_lugar.value,
                "categoria": campo_categoria.value,
                "precio": campo_precio.value,
                "stock": campo_stock.value,
                "estado": campo_estado.value,
                "descripcion": campo_descripcion.value,
            }
            try:
                adminController.guardar_producto(
                    nuevos_datos,
                    p["id_producto"] if es_edicion else None,
                )
            except ValueError as error:
                mensaje.value = str(error)
                pagina.update()
                return
            except Exception as error:
                print(f"Error al guardar producto: {error}")
                mensaje.value = "No fue posible guardar el producto."
                pagina.update()
                return

            cerrar()
            mostrar_notificacion(
                pagina,
                f"Producto '{nuevos_datos['nombre']}' "
                f"{'actualizado' if es_edicion else 'creado'}.",
            )
            cargar_productos()

        dialogo.actions = [
            ft.TextButton("Cancelar [Esc]", on_click=cerrar),
            ft.Button("Guardar", bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE, on_click=guardar),
        ]
        dialogo.actions_alignment = ft.MainAxisAlignment.END
        abrir()

    def eliminar_producto(p):
        """Pide confirmación y elimina el producto seleccionado."""
        def al_confirmar(confirmado):
            if not confirmado:
                return
            try:
                adminController.eliminar_producto(p["id_producto"])
                mostrar_notificacion(pagina, f"Producto '{p.get('nombre', '')}' eliminado.")
                cargar_productos()
            except ValueError as error:
                mostrar_notificacion(pagina, str(error), error=True)
            except Exception as error:
                print(f"Error al eliminar producto: {error}")
                mostrar_notificacion(pagina, "No fue posible eliminar el producto.", error=True)

        dialogo = confirmar_view(
            pagina,
            f"¿Eliminar el producto '{p.get('nombre', '')}' ({p.get('codigo', '')})? Esta acción no se puede deshacer.",
            al_confirmar,
        )
        pagina.overlay.append(dialogo)
        dialogo.open = True
        pagina.update()

    # ================== SECCIÓN: PERMISOS ==================

    facturadores = {}  # id (texto) -> usuario
    lista_facturadores = ft.Dropdown(label="Facturador", width=300)
    casillas = {p: ft.Checkbox(label=n, value=p == "vender", disabled=p == "vender")
                for p, n in CATALOGO.items()}
    campo_tope = ft.TextField(label="Tope % (0-100)", width=140, value="0", dense=True)

    def cargar_facturadores():
        facturadores.clear()
        facturadores.update({str(u["id_usuario"]): u for u in adminController.listar_usuarios()
                             if u.get("rol") == "Facturador"})
        lista_facturadores.options = [ft.dropdown.Option(key=k, text=u["nombre"]) for k, u in facturadores.items()]
        pagina.update()

    def mostrar_permisos_de(e=None):
        """Marca las casillas con los permisos guardados del facturador elegido."""
        if lista_facturadores.value not in facturadores:
            return
        try:
            actuales = permisosModel.cargar(int(lista_facturadores.value))
        except Exception as error:
            print(f"Error al cargar permisos: {error}")
            mostrar_notificacion(pagina, "No se pudieron cargar los permisos.", error=True)
            return
        for p, c in casillas.items():
            c.value = p == "vender" or p in actuales
        tope = actuales.get("descuentos")
        campo_tope.value = f"{tope:g}" if tope is not None else "0"
        pagina.update()

    lista_facturadores.on_select = mostrar_permisos_de

    def guardar_permisos(e=None):
        if lista_facturadores.value not in facturadores:
            mostrar_notificacion(pagina, "Elige un facturador.", error=True)
            return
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
            print(f"Error al guardar permisos: {error}")
            mostrar_notificacion(pagina, "No se pudieron guardar los permisos.", error=True)
            return
        mostrar_notificacion(pagina, "Permisos guardados.")

    # ================== SECCIÓN: BITÁCORA ==================

    filtro_desde = ft.TextField(label="Desde (AAAA-MM-DD)", width=170, dense=True)
    filtro_hasta = ft.TextField(label="Hasta (AAAA-MM-DD)", width=170, dense=True)
    filtro_usuario = ft.Dropdown(label="Usuario", width=200, dense=True)
    filtro_accion = ft.TextField(label="Acción", width=170, dense=True)
    tabla_bitacora = ft.DataTable(
        columns=[ft.DataColumn(ft.Text(t)) for t in
                 ("Fecha", "Usuario", "Acción", "Detalle", "Autorizó", "Motivo")],
        rows=[],
        border=ft.Border.all(1, ft.Colors.BLACK_26),
        border_radius=10,
        vertical_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
        horizontal_lines=ft.BorderSide(1, ft.Colors.BLACK_26),
    )
    filas_bitacora = []  # las que muestra la tabla: son las que se exportan

    def cargar_bitacora(e=None):
        try:
            filas = bitacoraModel.listar(
                filtro_desde.value.strip() or None, filtro_hasta.value.strip() or None,
                int(filtro_usuario.value) if filtro_usuario.value else None,
                filtro_accion.value.strip() or None)
            usuarios = adminController.listar_usuarios()
        except Exception as error:
            print(f"Error al cargar la bitácora: {error}")
            mostrar_notificacion(pagina, "No se pudo cargar la bitácora (revisa las fechas AAAA-MM-DD).", error=True)
            return
        filas_bitacora[:] = filas
        tabla_bitacora.rows = [
            ft.DataRow(cells=[ft.DataCell(ft.Text(formatear_fecha(f["fecha"]))),
                              ft.DataCell(ft.Text(f.get("nombre_usuario") or "-")),
                              ft.DataCell(ft.Text(f["accion"])),
                              ft.DataCell(ft.Text(f.get("detalle") or "")),
                              ft.DataCell(ft.Text(f.get("nombre_autoriza") or "")),
                              ft.DataCell(ft.Text(f.get("motivo") or ""))])
            for f in filas]
        filtro_usuario.options = [ft.dropdown.Option(key="", text="Todos")] + [
            ft.dropdown.Option(key=str(u["id_usuario"]), text=u["nombre"]) for u in usuarios]
        pagina.update()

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
            exportarBitacora.exportar(filas_bitacora, destino)
            mostrar_notificacion(pagina, f"Bitácora guardada en: {destino}")
        except Exception as error:
            print(f"Error al exportar la bitácora: {error}")
            mostrar_notificacion(pagina, "No se pudo exportar la bitácora.", error=True)

    # ================== SECCIÓN: RESPALDO ==================

    async def generar_respaldo(e):
        """Pide dónde guardar y genera el respaldo .sql de la base de datos."""
        fecha = datetime.now().strftime("%Y%m%d_%H%M%S")
        destino = await selector_archivos.save_file(
            dialog_title="Guardar respaldo de la base de datos",
            file_name=f"respaldo_{DB_NAME}_{fecha}.sql",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["sql"],
        )
        if not destino:
            return  # El usuario canceló el diálogo de guardado

        try:
            adminController.generar_respaldo(destino)
            mostrar_notificacion(pagina, f"Respaldo guardado en: {destino}")
        except ValueError as error:
            mostrar_notificacion(pagina, str(error), error=True)
        except Exception as error:
            print(f"Error al generar respaldo: {error}")
            mostrar_notificacion(pagina, "No se pudo generar el respaldo.", error=True)

    # ================== NAVEGACIÓN ENTRE SECCIONES ==================

    def crear_boton_seccion(nombre, texto, icono):
        """Crea un botón de sección del panel (se resalta cuando está activo)."""
        return ft.Button(
            texto,
            icon=icono,
            width=170,
            height=44,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                text_style=ft.TextStyle(size=15, weight="bold"),
            ),
            on_click=lambda e: mostrar_seccion(nombre),
        )

    def resaltar_boton_activo():
        """Pinta de azul el botón de la sección activa y deja los demás neutros."""
        for nombre, boton in botones_secciones.items():
            activo = nombre == seccion_actual["valor"]
            boton.style = ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                text_style=ft.TextStyle(size=15, weight="bold"),
                bgcolor=ft.Colors.BLUE_700 if activo else None,
                color=ft.Colors.WHITE if activo else None,
            )

    def mostrar_seccion(nombre):
        """Muestra solo el contenedor de la sección elegida."""
        seccion_actual["valor"] = nombre
        contenedores = {
            "indicadores": contenedor_indicadores,
            "usuarios": contenedor_usuarios,
            "productos": contenedor_productos,
            "negocio": contenedor_negocio,
            "permisos": contenedor_permisos,
            "bitacora": contenedor_bitacora,
            "respaldo": contenedor_respaldo,
        }
        for clave, contenedor in contenedores.items():
            contenedor.visible = clave == nombre
        resaltar_boton_activo()
        pagina.update()
        if nombre in ("permisos", "bitacora"):
            recargar_seccion_actual()

    def recargar_seccion_actual():
        """Recarga los datos de la sección que está visible (atajo F5)."""
        if seccion_actual["valor"] == "indicadores":
            cargar_indicadores()
        elif seccion_actual["valor"] == "usuarios":
            cargar_usuarios()
        elif seccion_actual["valor"] == "productos":
            cargar_productos()
        elif seccion_actual["valor"] == "permisos":
            cargar_facturadores()
        elif seccion_actual["valor"] == "bitacora":
            cargar_bitacora()
        # Respaldo no tiene datos que recargar

    # ================== CONTENIDO DE CADA SECCIÓN ==================

    # -------- Indicadores --------
    contenedor_indicadores = ft.Container(
        expand=True,
        visible=True,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Resumen del sistema", size=17, weight="bold"),
                        ft.Button(
                            "Recargar [F5]",
                            icon=ft.Icons.REFRESH,
                            on_click=lambda e: cargar_indicadores(),
                            width=180,
                            height=40,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Divider(),
                ft.Column(
                    [
                        fila_tarjetas,
                        ft.Text("Últimas ventas registradas", size=15, weight="bold"),
                        ft.Row(
                            [tabla_ventas],
                            scroll=ft.ScrollMode.ALWAYS,
                        ),
                    ],
                    expand=True,
                    scroll=ft.ScrollMode.ALWAYS,
                    spacing=15,
                ),
            ],
            expand=True,
            spacing=10,
        ),
    )

    # -------- Usuarios --------
    btn_nuevo_usuario = ft.Button(
        "➕ Nuevo usuario",
        icon=ft.Icons.PEOPLE_ALT,
        on_click=lambda e: dialogo_usuario(),
        width=200,
        height=40,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            text_style=ft.TextStyle(size=15, weight="bold"),
        ),
    )
    btn_recargar_usuarios = ft.Button(
        "Recargar [F5]",
        icon=ft.Icons.REFRESH,
        on_click=lambda e: cargar_usuarios(),
        width=180,
        height=40,
    )

    contenedor_usuarios = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de usuarios", size=17, weight="bold"),
                        contador_usuarios,
                        ft.Row([btn_recargar_usuarios, btn_nuevo_usuario], spacing=5),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Divider(),
                ft.Container(
                    expand=True,
                    content=ft.Column(
                        [ft.Row([tabla_usuarios], scroll=ft.ScrollMode.ALWAYS)],
                        expand=True,
                        scroll=ft.ScrollMode.ALWAYS,
                    ),
                ),
            ],
            expand=True,
            spacing=10,
        ),
    )

    # -------- Productos --------
    btn_buscar_producto = ft.Button(
        "Buscar",
        icon=ft.Icons.SEARCH,
        on_click=lambda e: cargar_productos(),
        width=130,
        height=40,
    )
    btn_nuevo_producto = ft.Button(
        "➕ Nuevo producto",
        icon=ft.Icons.INVENTORY_2,
        on_click=lambda e: dialogo_producto(),
        width=220,
        height=40,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            text_style=ft.TextStyle(size=15, weight="bold"),
        ),
    )
    btn_recargar_productos = ft.Button(
        "Recargar [F5]",
        icon=ft.Icons.REFRESH,
        on_click=lambda e: cargar_productos(),
        width=180,
        height=40,
    )

    contenedor_productos = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Gestión de productos", size=17, weight="bold"),
                        contador_productos,
                        campo_buscar,
                        ft.Row(
                            [btn_buscar_producto, btn_recargar_productos, btn_nuevo_producto],
                            spacing=5,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Divider(),
                ft.Container(
                    expand=True,
                    content=ft.Column(
                        [ft.Row([tabla_productos], scroll=ft.ScrollMode.ALWAYS)],
                        expand=True,
                        scroll=ft.ScrollMode.ALWAYS,
                    ),
                ),
            ],
            expand=True,
            spacing=10,
        ),
    )

    # -------- Negocio --------
    cfg = configModel.todas()
    campo_nombre_negocio = ft.TextField(label="Nombre del negocio", width=400, value=cfg["nombre_negocio"])
    campo_nit = ft.TextField(label="NIT", width=400, value=cfg["nit"])
    campo_direccion = ft.TextField(label="Dirección", width=400, value=cfg["direccion"])
    campo_telefono = ft.TextField(label="Teléfono", width=400, value=cfg["telefono"])
    logo_nuevo = {"ruta": None}  # logo elegido, se copia al guardar
    vista_logo = ft.Image(src=logo_ui(), width=96, height=96)

    async def elegir_logo(e):
        archivos = await selector_archivos.pick_files(
            dialog_title="Elegir logo", file_type=ft.FilePickerFileType.IMAGE
        )
        if archivos:
            logo_nuevo["ruta"] = archivos[0].path
            vista_logo.src = archivos[0].path
            pagina.update()

    def guardar_negocio(e=None):
        nombre = campo_nombre_negocio.value.strip()
        if not nombre:
            mostrar_notificacion(pagina, "El nombre del negocio es obligatorio.", error=True)
            return
        valores = {
            "nombre_negocio": nombre,
            "nit": campo_nit.value.strip(),
            "direccion": campo_direccion.value.strip(),
            "telefono": campo_telefono.value.strip(),
        }
        try:
            if logo_nuevo["ruta"]:
                destino_logo = os.path.join(CARPETA_APP, "assets", "logo_negocio.png")
                if not (os.path.exists(destino_logo) and os.path.samefile(logo_nuevo["ruta"], destino_logo)):
                    shutil.copyfile(logo_nuevo["ruta"], destino_logo)
                valores["logo"] = "assets/logo_negocio.png"
                logo_nuevo["ruta"] = None
            configModel.guardar(valores)
        except Exception as error:
            print(f"Error al guardar el negocio: {error}")
            mostrar_notificacion(pagina, "No se pudo guardar los datos del negocio.", error=True)
            return
        pagina.title = titulo_ventana()
        vista_logo.src = logo_ui()
        pagina.update()
        mostrar_notificacion(pagina, "Datos del negocio guardados.")

    contenedor_negocio = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Text("Datos del negocio", size=17, weight="bold"),
                ft.Divider(),
                campo_nombre_negocio, campo_nit, campo_direccion, campo_telefono,
                ft.Row([vista_logo, ft.Button("Elegir logo", icon=ft.Icons.IMAGE, on_click=elegir_logo)], spacing=15),
                ft.Button("Guardar", icon=ft.Icons.SAVE, bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE,
                          width=200, height=44, on_click=guardar_negocio),
            ],
            expand=True,
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
        ),
    )

    # -------- Permisos --------
    contenedor_permisos = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Text("Permisos por facturador", size=17, weight="bold"),
                ft.Divider(),
                lista_facturadores,
                *[ft.Row([c, campo_tope] if p == "descuentos" else [c]) for p, c in casillas.items()],
                ft.Button("Guardar", icon=ft.Icons.SAVE, bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE,
                          width=200, height=44, on_click=guardar_permisos),
            ],
            expand=True,
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
        ),
    )

    # -------- Bitácora --------
    contenedor_bitacora = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Text("Bitácora de acciones", size=17, weight="bold"),
                ft.Row([filtro_desde, filtro_hasta, filtro_usuario, filtro_accion,
                        ft.Button("Buscar", icon=ft.Icons.SEARCH, on_click=cargar_bitacora, height=40),
                        ft.Button("Exportar a Excel", icon=ft.Icons.SAVE_ALT, on_click=exportar_bitacora, height=40)],
                       spacing=8, wrap=True),
                ft.Divider(),
                ft.Container(
                    expand=True,
                    content=ft.Column(
                        [ft.Row([tabla_bitacora], scroll=ft.ScrollMode.ALWAYS)],
                        expand=True,
                        scroll=ft.ScrollMode.ALWAYS,
                    ),
                ),
            ],
            expand=True,
            spacing=10,
        ),
    )

    # -------- Respaldo --------
    btn_generar_respaldo = ft.Button(
        "💾 Generar respaldo (.sql)",
        icon=ft.Icons.SAVE_ALT,
        bgcolor=ft.Colors.GREEN,
        color=ft.Colors.WHITE,
        width=280,
        height=50,
        on_click=generar_respaldo,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            text_style=ft.TextStyle(size=16, weight="bold"),
        ),
    )

    contenedor_respaldo = ft.Container(
        expand=True,
        visible=False,
        content=ft.Column(
            [
                ft.Text("Respaldo de la base de datos", size=17, weight="bold"),
                ft.Divider(),
                ft.Container(
                    padding=30,
                    border_radius=15,
                    bgcolor=ft.Colors.WHITE,
                    shadow=ft.BoxShadow(
                        blur_radius=12,
                        spread_radius=2,
                        color=ft.Colors.BLACK_12
                    ),
                    content=ft.Column(
                        [
                            ft.Text("Base de datos del sistema", size=16, weight="bold"),
                            ft.Text(f"Base de datos: {DB_NAME}"),
                            ft.Text(f"Servidor: {DB_HOST}:{DB_PORT}"),
                            ft.Text(f"Usuario: {DB_USER}"),
                            ft.Divider(),
                            ft.Text(
                                "El respaldo guarda todas las tablas del sistema en un archivo "
                                ".sql que puedes restaurar con phpMyAdmin o la consola de MySQL.",
                                size=13,
                            ),
                            ft.Text(
                                "Requiere que 'mysqldump' esté disponible en el sistema "
                                "(viene instalado junto con MySQL, Laragon o XAMPP).",
                                size=13,
                                color=ft.Colors.BLACK_54,
                            ),
                            btn_generar_respaldo,
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=15,
                    ),
                ),
            ],
            expand=True,
            spacing=10,
        ),
    )

    # ================== ESTRUCTURA DEL PANEL ==================

    botones_secciones = {
        "indicadores": crear_boton_seccion("indicadores", "📊 Indicadores", ft.Icons.DASHBOARD),
        "usuarios": crear_boton_seccion("usuarios", "👥 Usuarios", ft.Icons.PEOPLE_ALT),
        "productos": crear_boton_seccion("productos", "📦 Productos", ft.Icons.INVENTORY_2),
        "negocio": crear_boton_seccion("negocio", "🏪 Negocio", ft.Icons.STORE),
        "permisos": crear_boton_seccion("permisos", "🔐 Permisos", ft.Icons.LOCK),
        "bitacora": crear_boton_seccion("bitacora", "📜 Bitácora", ft.Icons.HISTORY),
        "respaldo": crear_boton_seccion("respaldo", "💾 Respaldo", ft.Icons.SAVE_ALT),
    }

    def teclado(e: ft.KeyboardEvent) -> bool:
        """F5 recarga la sección actual."""
        if e.key == "F5":
            recargar_seccion_actual()
            return True
        return False

    # Encabezado de sección, como en Inventario
    header = ft.Row([ft.Text("Panel de administración", size=17, weight="bold"),
                     ft.Text(f"Administrador: {admin.get('nombre', '')}", size=15)],
                    spacing=15)

    contenido = (
        ft.Column(
            [
                header,
                ft.Container(
                    bgcolor=ft.Colors.WHITE,
                    border=ft.Border.all(1, ft.Colors.BLACK),
                    padding=ft.Padding.symmetric(horizontal=20, vertical=10),
                    content=ft.Row(
                        list(botones_secciones.values()),
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=15,
                    ),
                ),
                ft.Container(
                    expand=True,
                    padding=20,
                    content=ft.Column(
                        [
                            contenedor_indicadores,
                            contenedor_usuarios,
                            contenedor_productos,
                            contenedor_negocio,
                            contenedor_permisos,
                            contenedor_bitacora,
                            contenedor_respaldo,
                        ],
                        expand=True,
                        spacing=0,
                    ),
                ),
            ],
            expand=True,
            spacing=8,
        )
    )

    # Resalto el botón de la sección con la que arranca el panel
    resaltar_boton_activo()

    # Usuarios ya cargada al abrir: si no, la pestaña salía vacía hasta Recargar
    try:
        cargar_usuarios()
    except Exception as err:
        print(f"No se pudo cargar la lista de usuarios: {err}")

    # Los datos se recargan cada vez que se entra al panel (ya montado)
    def al_mostrar():
        recargar_seccion_actual()

    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=al_mostrar)
