"""
Vista para crear nuevos usuarios del sistema POS.

Muestra un formulario con campos de nombre, usuario, contraseña y rol.
La contraseña se solicita para todos los roles disponibles. Solo los usuarios
con rol Admin o Administrador (o con un administrador desbloqueado en
contexto.admin) pueden usar esta vista. Tras guardar o cancelar vuelve a Vender.
"""

import flet as ft
from controllers import usuarioController
from utils.notificaciones import mostrar_notificacion
from utils.roles import es_administrador
from ui.shell import Seccion, Contexto
# Vista para crear usuarios desde la interfaz del sistema.

def nuevoUsuario(contexto: Contexto) -> Seccion:
    """
    Renderiza el formulario de creación de usuarios.

    Parámetros:
        contexto -> Página, usuario logueado, administrador desbloqueado y navegación.
    """
    pagina = contexto.pagina
    usuario = contexto.usuario

    if not es_administrador(usuario.get("rol")) and not contexto.admin:
        return Seccion(contenido=ft.Text("No tienes permiso para crear usuarios."))

    # ---------------- FUNCIONES ----------------

    def guardar(e):
        """
        Valida los campos y guarda el nuevo usuario en la base de datos.
        Si la validación falla o hay un error, muestra una notificación de error.
        Al guardar exitosamente, muestra confirmación y vuelve al menú.
        """
        # Verifico que ningún campo obligatorio esté vacío
        if not nombre.value.strip() or not usuario_field.value.strip() or not password.value.strip():
            mostrar_notificacion(pagina, "Completa todos los campos obligatorios.", error=True)
            return

        try:
            # Llamo al controller para persistir el usuario
            id_usuario = usuarioController.guardar_usuario(
                nombre.value.strip(), usuario_field.value.strip(), password.value, rol.value
            )
            mostrar_notificacion(pagina, f"Usuario #{id_usuario} creado correctamente.")
            nombre.value = usuario_field.value = password.value = ""
            contexto.ir_a("vender")
        except Exception as error:
            print(f"Error al crear usuario: {error}")
            mostrar_notificacion(pagina, "No fue posible crear el usuario.", error=True)

    def cancelar(e):
        """Cancela la creación y vuelve al menú sin guardar cambios."""
        contexto.ir_a("vender")  # Regresar sin guardar

    # ---------------- CAMPOS DE TEXTO ----------------

    # Campo de nombre completo del nuevo usuario
    nombre = ft.TextField(label="Nombre", width=300)

    # Campo de nombre de usuario (login)
    usuario_field = ft.TextField(label="Usuario", width=300)

    # Campo de contraseña: oculta el texto y permite revelarlo con el ícono de ojo
    password = ft.TextField(label="Contraseña", password=True, can_reveal_password=True, width=300)

    def seleccionar_rol(e):
        """
        Callback del dropdown de rol.
        Ambos roles permitidos requieren contraseña propia.
        """
        password.disabled = False
        pagina.update()

    # Solo se pueden crear usuarios con roles autorizados por el sistema.
    rol = ft.Dropdown(
        label="Rol",
        options=[
            ft.dropdown.Option("Admin"),         # Acceso total al sistema
            ft.dropdown.Option("Facturador"),    # Operación limitada, sin funciones administrativas
        ],
        value="Admin",                           # Valor por defecto
        on_select=seleccionar_rol,               # Se dispara al cambiar la selección
        width=300
    )

    # Estado inicial del campo de contraseña según el rol por defecto
    password.disabled = False


    # ---------------- BOTONES ----------------

    # Botón de guardado: llama a la función guardar() al hacer clic
    boton_guardar = ft.Button("Guardar ", on_click=guardar)

    # Botón de cancelar: vuelve al menú principal sin guardar
    boton_cancelar = ft.Button("Cancelar ", on_click=cancelar)

    # ---------------- DISEÑO DE LA PANTALLA ----------------
    # Formulario vertical centrado con todos los campos y botones de acción
    # Los botones se colocan en una Row centrada para que aparezcan lado a lado
    contenido = (
        ft.Column(
            [
                ft.Text("Crear Nuevo Usuario", style=ft.TextStyle(size=20, weight="bold")),
                nombre,                           # Campo nombre
                usuario_field,                    # Campo usuario
                password,                         # Contraseña del usuario nuevo
                rol,                              # Selector de rol
                ft.Row([boton_guardar, boton_cancelar], alignment=ft.MainAxisAlignment.CENTER),
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=20,
        )
    )

    return Seccion(contenido=contenido)
