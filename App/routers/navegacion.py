"""
Módulo central de navegación del sistema POS.

Define todas las rutas (pantallas) disponibles en la aplicación y
las funciones de redirección entre ellas. Cada función `ir_a_*`
es un wrapper que llama a la vista correspondiente pasándole los
callbacks necesarios para que cada pantalla pueda navegar a las
demás (volver al inicio, ir al menú, etc.).

Este patrón evita acoplamiento directo entre vistas: ninguna vista
importa a otra, simplemente recibe funciones de navegación como
parámetros. Esto facilita mantener y reorganizar el flujo de la app.

La función principal `configurar_rutas` retorna:
  - Un diccionario `rutas` con las funciones de navegación indexadas
    por nombre, para poder invocarlas desde cualquier parte del sistema
    (por ejemplo, desde main.py al abrir ventanas secundarias).
  - La función `ir_a_inicio` como ruta por defecto.
"""

# Módulo central de navegación.
# Define las rutas y redirige entre las pantallas del sistema.
import flet as ft

from views.vender import vender
from views.remision import remision
from views.comprar import compras_view
from views.inventario import inventario
from views.consultarFacturas import consultarFacturas
from views.crearUsuario import nuevoUsuario
from views.entradas import entradas_view
from views.actualizarFacturas import actualizar_facturas_view
from views.adminPanel import admin_panel_view
from utils.roles import es_administrador
from utils.solicitarAdmin import solicitar_password_admin
from ui.shell import Seccion


# Función encargada de centralizar las rutas de la aplicación
def configurar_rutas(pagina, shell):
    """
    Crea y retorna todas las rutas de navegación de la aplicación.

    Cada función interna (`ir_a_*`) actúa como un intermediario
    que recibe los callbacks de navegación que la vista necesita y se
    los pasa. Así, cada vista sabe a dónde puede ir pero no conoce
    las demás vistas directamente.

    Parámetros:
        pagina (ft.Page): La ventana principal de Flet. Se pasa a cada
                          vista para que pueda manipular el contenido
                          de la página.
        shell (Shell): La carcasa; "volver al menú/inicio" de las vistas
                       viejas regresa a ella.

    Retorna:
        tuple: Una tupla con:
            - dict: Diccionario `{nombre_ruta: función}` que mapea
                    nombres de ruta a funciones de navegación.
            - callable: La función `ir_a_inicio` como ruta por defecto.
    """

    # -------- INICIO --------
    def ir_a_inicio():
        """
        Navega a la pantalla de inicio (splash / bienvenida).
        No requiere datos de usuario ya que es la primera pantalla
        que se muestra al abrir la aplicación.
        """
        shell.montar()  # la bienvenida ya no existe: vuelve a la carcasa

    # -------- ADMINISTRACIÓN --------
    def ir_a_admin():
        """
        Abre el Panel de Administración.

        Antes de mostrar el panel se solicita la contraseña de un
        administrador (diálogo modal). Si la contraseña es correcta se
        abre el panel con los datos del admin autenticado; si se cancela
        no ocurre nada y el usuario sigue en la pantalla de bienvenida.
        """
        def al_autorizar(admin):
            """Se ejecuta al validar (dict) o cancelar (False) la contraseña."""
            if admin:
                admin_panel_view(pagina, ir_a_inicio, admin)

        dialogo = solicitar_password_admin(pagina, al_autorizar)
        pagina.overlay.append(dialogo)
        dialogo.open = True
        pagina.update()

    # -------- LOGIN --------
    def ir_a_login():
        """
        Navega a la pantalla de login.
        Recibe callbacks para volver al inicio (si el usuario cancela)
        o ir al menú principal (cuando el login es exitoso).
        """
        shell.mostrar_login()

    # -------- MENU --------
    def ir_a_menu(usuario):
        """
        Navega al menú principal del sistema.
        Es la pantalla central desde donde el usuario accede a todas
        las funcionalidades del POS.

        Parámetros:
            usuario (dict): Objeto con los datos del usuario logueado
                            (id, nombre, rol, etc.). Se usa para
                            personalizar el menú según permisos y
                            para pasar a las vistas que lo necesiten.
        """
        shell.montar()  # el menú de botones ya no existe: vuelve a la carcasa

    # -------- VENDER --------
    def ir_a_vender(usuario):
        """
        Navega a la pantalla de ventas (facturación).
        Permite al usuario registrar nuevas ventas y generar facturas.

        Parámetros:
            usuario (dict): Datos del usuario que está realizando la venta.
        """
        vender(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario       # Usuario logueado
        )

    # -------- REMISION --------
    def ir_a_remision(usuario):
        """
        Navega a la pantalla de remisiones.
        Las remisiones son documentos que acompañan la entrega
        de mercancía sin implicar una transacción de venta directa.

        Parámetros:
            usuario (dict): Datos del usuario que genera la remisión.
        """
        remision(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario       # Usuario logueado
        )

    def ir_a_compras(usuario):
        """
        Navega a la pantalla de compras.
        Permite registrar las compras de mercancía al proveedor,
        actualizando el inventario y generando los registros
        correspondientes.

        Parámetros:
            usuario (dict): Datos del usuario que registra la compra.
        """
        compras_view(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario       # Usuario logueado
        )

    def ir_a_inventario(usuario):
        """
        Navega a la pantalla de inventario.
        Muestra el estado actual del stock de productos, permite
        consultar existencias y realizar ajustes.

        Parámetros:
            usuario (dict): Datos del usuario que consulta el inventario.
        """
        inventario(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario       # Usuario logueado
        )

    def ir_a_entradas(usuario, admin_authorized=False):
        """
        Navega a la pantalla de entradas.
        Registra las entradas de mercancía al almacén, ya sea por
        compras, devoluciones u otros movimientos.

        Parámetros:
            usuario (dict): Datos del usuario que registra la entrada.
        """
        if not es_administrador(usuario.get("rol")) and not admin_authorized:
            ir_a_menu(usuario)
            return
        entradas_view(pagina, ir_a_inicio, ir_a_menu, usuario)

    def ir_a_consultar_facturas(usuario):
        """
        Navega a la pantalla de consulta de facturas.
        Permite buscar, filtrar y revisar facturas emitidas
        anteriormente en el sistema.

        Parámetros:
            usuario (dict): Datos del usuario que realiza la consulta.
        """
        consultarFacturas(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario       # Usuario logueado
        )

    def ir_a_actualizar_facturas(usuario, admin_authorized=False):
        """
        Navega a la pantalla de actualización de facturas.
        Permite modificar facturas existentes (corregir errores,
        agregar ítems, anular, etc.).

        Parámetros:
            usuario (dict): Datos del usuario que realiza la actualización.

        Nota: Esta vista solo recibe ir_a_menu como ruta de retorno,
        no ir_a_inicio, ya que se espera que el usuario siempre
        regrese al menú después de actualizar.
        """
        if not es_administrador(usuario.get("rol")) and not admin_authorized:
            ir_a_menu(usuario)
            return
        actualizar_facturas_view(pagina, ir_a_menu, usuario)

    def ir_a_nuevo_usuario(usuario, admin_authorized=False):
        """
        Navega a la pantalla de creación de usuarios.
        Permite registrar nuevos usuarios en el sistema con su
        nombre, contraseña y rol/permisos.

        Parámetros:
            usuario (dict): Datos del usuario administrador que está
                            creando el nuevo usuario.
        """
        nuevoUsuario(
            pagina,
            ir_a_inicio,  # Volver al inicio
            ir_a_menu,    # Volver al menú principal
            usuario,      # Usuario logueado
            admin_authorized=admin_authorized
        )

    # Diccionario con las rutas principales para poder abrirlas desde otras partes del sistema
    # Este diccionario se usa principalmente desde main.py cuando se abre
    # una ventana secundaria con una vista específica (POS_VIEW).
    # Las claves deben coincidir con los valores que maneja main.py.
    rutas = {
        "inicio": ir_a_inicio,
        "login": ir_a_login,
        "menu": ir_a_menu,
        "admin": ir_a_admin,
        "vender": ir_a_vender,
        "remision": ir_a_remision,
        "compras": ir_a_compras,
        "inventario": ir_a_inventario,
        "entradas": ir_a_entradas,
        "consultar_facturas": ir_a_consultar_facturas,
        "actualizar_facturas": ir_a_actualizar_facturas,
        "nuevo_usuario": ir_a_nuevo_usuario,
    }

    return rutas, ir_a_inicio


# -------- ADAPTADOR TEMPORAL (Tarea 6 lo borra) --------
# Mientras una vista vieja no devuelva una Seccion, su ítem del menú abre la vista
# vieja (que toma la página entera); su "volver" llama a shell.montar(), que rearma
# la carcasa mostrando esta sección de relevo.
def registrar_vistas_viejas(pagina, shell):
    """Registra en la carcasa un adaptador por cada vista vieja. Devuelve las rutas."""
    rutas, _ = configurar_rutas(pagina, shell)
    abrir = {
        "vender": lambda u, kw: rutas["vender"](u),
        "pedidos_web": lambda u, kw: rutas["vender"](u),  # el diálogo F9 vive en Vender
        "facturas": lambda u, kw: rutas["consultar_facturas"](u),
        "inventario": lambda u, kw: rutas["inventario"](u),
        "compras": lambda u, kw: rutas["compras"](u),
        "remisiones": lambda u, kw: rutas["remision"](u),
        "entradas": lambda u, kw: rutas["entradas"](u, admin_authorized="admin" in kw),
        "admin": lambda u, kw: admin_panel_view(pagina, shell.montar, kw.get("admin") or u),
    }

    def adaptador(clave):
        def fabrica(ctx):
            def mostrar():
                abrir[clave](ctx.usuario, shell.kw)
            relevo = ft.Container(
                ft.Button(f"Abrir {clave.replace('_', ' ').capitalize()}", on_click=lambda e: mostrar()),
                alignment=ft.Alignment.CENTER, expand=True)
            return Seccion(relevo, al_mostrar=mostrar)
        return fabrica

    for clave in abrir:
        shell.registrar(clave, adaptador(clave))
    return rutas
