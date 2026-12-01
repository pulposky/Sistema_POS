"""
Vista de inicio de sesión del sistema POS.

Muestra un formulario con campos de usuario y contraseña dentro de una tarjeta
centrada. Devuelve una Seccion que la carcasa (ui/shell.py) muestra sin menú.

Atajos de teclado:
    Enter  -> Intenta iniciar sesión (desde cualquier campo).

Navegación:
    al_entrar(d) -> La carcasa entra al sistema con el usuario autenticado.
"""

import flet as ft
from models import loginModel
from ui.shell import Seccion
from utils.marca import logo_ui
# =========================================================
# LOGIN
# =========================================================
def login_view(pagina: ft.Page, al_entrar) -> Seccion:
    """
    Construye la pantalla de login y maneja la autenticación.

    Parámetros:
        pagina     -> Instancia de la página Flet actual.
        al_entrar  -> Callback al autenticarse; recibe el diccionario del usuario.
    """

    # ---------------- FUNCIONES ----------------

    # Valido el usuario y la contraseña cuando el usuario intenta ingresar
    def actualizar_mensaje():
        """Valida credenciales y navega al menú si son correctas."""
        if usuario.value == "" and password.value == "":
            # Ambos campos vacíos: muestro advertencia en naranja
            mensaje.value = "Ingresa tu usuario y contraseña."
            mensaje.color = "orange"
        else:
            # Si las credenciales son correctas navego al menu
            resultado = loginModel.iniciar_sesion(usuario.value, password.value)
            if resultado:
                # Login exitoso: la carcasa reemplaza esta pantalla por el menú
                al_entrar(resultado)
                return
            elif loginModel.ultimo_bloqueo:
                # Demasiados fallos: aviso hasta qué hora no se puede entrar
                mensaje.value = ("Usuario bloqueado por demasiados intentos. "
                                 f"Podrá entrar a las {loginModel.ultimo_bloqueo:%H:%M}, "
                                 "o pide a un administrador que lo desbloquee.")
                mensaje.color = "red"
            else:
                # Credenciales incorrectas: muestro mensaje en rojo
                mensaje.value = "Usuario o contraseña incorrectos."
                mensaje.color = "red"

        # Refresco la pantalla para mostrar el mensaje actualizado
        pagina.update()

    # ---------------- CONTROLES ----------------

    # Campo de texto para el usuario
    # autofocus=True coloca el cursor aquí al cargar la vista
    # on_submit se dispara al presionar Enter
    usuario = ft.TextField(
        label="Usuario",
        width=250,
        autofocus=True,
        on_submit=lambda e: actualizar_mensaje()
    )

    # Campo de texto para la contraseña, oculta lo que escribe el usuario
    # password=True oculta el texto con asteriscos
    # can_reveal_password=True muestra un ícono de ojo para revelar la contraseña
    password = ft.TextField(
        label="Contraseña",
        password=True,
        width=250,
        on_submit=lambda e: actualizar_mensaje(),
        can_reveal_password=True
    )

    # Logo del negocio
    logo = ft.Image(
        src=logo_ui(),
        width=200,
        height=100
    )

    # Texto que muestra mensajes de error o exito
    mensaje = ft.Text("")

    # Boton para iniciar sesion
    # El texto indica que también puede usar Enter como atajo
    btn_login = ft.Button(
        "Ingresar [Enter]",
        bgcolor="green",
        color="white",
        width=200,
        on_click=lambda e: actualizar_mensaje()
    )

    # ---------------- INTERFAZ ----------------
    # Construyo la interfaz como un Container con estilo de tarjeta (sombra y bordes redondeados)
    # que contiene una Columna centrada con todos los controles apilados verticalmente
    return Seccion(
        ft.Container(
            content=ft.Column(
                [
                    logo,                                      # Logo arriba
                    ft.Text("Sistema de Punto de Venta", size=22, weight="bold"),  # Título
                    ft.Text("Inicio de sesión"),               # Subtítulo
                    usuario,                                    # Campo de usuario
                    password,                                   # Campo de contraseña
                    btn_login,                                  # Botón de ingreso
                    mensaje                                     # Mensaje de éxito/error
                ],
                alignment=ft.MainAxisAlignment.CENTER,         # Centrado vertical
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,  # Centrado horizontal
                spacing=15,                                    # Espacio entre elementos
                tight=True                                     # Alto justo, para quedar centrada
            ),
            padding=30,                                        # Relleno interior
            border_radius=15,                                  # Bordes redondeados
            bgcolor=ft.Colors.WHITE,                           # Fondo blanco
            shadow=ft.BoxShadow(                               # Sombra para efecto tarjeta
                blur_radius=12,
                spread_radius=2,
                color=ft.Colors.BLACK_12
            )
        )
    )
