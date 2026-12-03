import flet as ft

from models.loginModel import autenticar_admin

# ============================================================================
# MÓDULO DE SOLICITUD DE CONTRASEÑA DE ADMINISTRADOR
# ============================================================================
# Muestra un diálogo modal que pide la contraseña de un administrador antes de
# permitir el acceso a una función restringida (por ejemplo, cuando un Aprendiz
# quiere entrar a Entradas, Nuevo Usuario o Actualizar Facturas, o cuando se
# abre el Panel de Administración desde la pantalla de bienvenida).
#
# Si la contraseña coincide con la de algún administrador, el diálogo se cierra
# y se notifica al callback con los datos del administrador autenticado (dict).
# Si el usuario cancela (Escape o botón), se notifica con False. Si la
# contraseña es incorrecta, se muestra el error y el diálogo permanece abierto
# para reintentar.
#
# Uso típico (desde el menú principal o desde el inicio):
#   dialogo = solicitar_password_admin(pagina, mi_callback)
#   pagina.overlay.append(dialogo)
#   dialogo.open = True
#   pagina.update()
# ============================================================================


MAX_INTENTOS = 5


def solicitar_password_admin(pagina: ft.Page, callback, id_usuario=None, al_bloquear=None, fallos_previos=0, al_fallar=None):
    """
    Crea un diálogo modal que solicita la contraseña de un administrador.

    Parámetros:
        pagina (ft.Page): Página de Flet donde se mostrará el diálogo.
        callback (callable): Función que se ejecuta al terminar. Recibe:
            - dict: Datos del administrador autenticado (id_usuario, nombre,
              usuario, rol) si la contraseña fue correcta.
            - False: Si el usuario canceló el diálogo o falló 5 veces seguidas.
        id_usuario: quien pide la clave (para la bitácora de intentos fallidos).
        al_bloquear (callable): se llama tras el 5.º fallo, antes del callback.
        fallos_previos (int): claves falladas que la carcasa ya lleva contadas (sobreviven a cerrar el diálogo).
        al_fallar (callable): recibe el total de fallos tras cada clave incorrecta.

    Retorna:
        ft.AlertDialog: Componente de diálogo listo para mostrarse.
    """
    dialogo_cerrado = False
    fallos = fallos_previos

    def cerrar_dialogo():
        """Cierra el diálogo y restaura el teclado anterior."""
        nonlocal dialogo_cerrado
        if dialogo_cerrado:
            return
        dialogo_cerrado = True
        dialog.open = False
        pagina.update()

    def validar(e=None):
        """Valida la contraseña y, si es de un admin, autoriza el acceso."""
        # Evito que Enter dispare la validación dos veces (campo + teclado)
        if dialogo_cerrado:
            return

        # Comparo la contraseña contra la de cualquier administrador
        admin = autenticar_admin(campo_password.value)
        if admin:
            cerrar_dialogo()
            callback(admin)   # ← autorizado (dict con los datos del admin)
        else:
            # Contraseña incorrecta: muestro error y dejo reintentar (hasta MAX_INTENTOS)
            nonlocal fallos
            fallos += 1
            if al_fallar:
                al_fallar(fallos)
            if fallos >= MAX_INTENTOS:
                cerrar_dialogo()
                try:  # la bitácora nunca debe impedir el cierre
                    from models.bitacoraModel import registrar
                    registrar(id_usuario, "clave_admin_fallida", f"{MAX_INTENTOS} intentos fallidos")
                except Exception:
                    pass
                if al_bloquear:
                    al_bloquear()
                callback(False)
                return
            mensaje.value = "Contraseña de administrador incorrecta."
            mensaje.color = ft.Colors.RED
            campo_password.value = ""
            pagina.update()

    def cancelar(e=None):
        """Cierra el diálogo y notifica que el usuario canceló."""
        if dialogo_cerrado:
            return
        cerrar_dialogo()
        callback(False)  # ← canceló

    async def teclado(e: ft.KeyboardEvent):
        """Maneja las teclas Escape y Enter del diálogo."""
        if e.key == "Escape":
            cancelar()
        elif e.key == "Enter":
            validar()

    # Campo donde se escribe la contraseña del administrador
    campo_password = ft.TextField(
        label="Contraseña de administrador",
        password=True,
        can_reveal_password=True,
        width=300,
        autofocus=True,
        on_submit=validar
    )

    # Texto para mostrar el mensaje de error si la contraseña es incorrecta
    mensaje = ft.Text("", size=12)

    # Construyo el diálogo modal con el aviso, el campo y los botones
    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text("Acceso restringido", weight="bold"),
        content=ft.Column(
            [
                ft.Text("Esta opción está reservada a administradores.", size=13),
                ft.Text("Ingrese la contraseña de un administrador para continuar.", size=13),
                campo_password,
                mensaje
            ],
            width=320,
            height=160,
            spacing=10
        ),
        actions=[
            ft.TextButton("Cancelar [Esc]", on_click=cancelar),
            ft.Button(
                "Aceptar [Enter]",
                bgcolor=ft.Colors.GREEN,
                color=ft.Colors.WHITE,
                on_click=validar
            )
        ],
        actions_alignment=ft.MainAxisAlignment.END
    )

    # El teclado del diálogo lo enruta la carcasa (ui/shell.py)
    dialog.al_teclado = teclado
    return dialog
