"""
Módulo principal del sistema POS (Punto de Venta).

Este archivo es el punto de entrada de la aplicación Flet.
Se encarga de:
  - Crear y configurar la ventana principal del sistema.
  - Probar la conexión a la base de datos antes de iniciar.
  - Abrir la carcasa (ui/shell.py) en el inicio de sesión: una sola ventana.

La app se ejecuta con `ft.run(main, assets_dir="assets")` al final
del archivo, lo que arranca el loop de eventos de Flet.
"""

import flet as ft

# Punto de entrada principal del sistema.
# Aquí se inicia la aplicación y se define el comportamiento inicial de la ventana.
from routers.navegacion import registrar_secciones

# ---------------- BASE DE DATOS ----------------
from database import migrar
from database.bd import conectar
from ui.shell import Shell
from utils.marca import titulo_ventana


def probar_conexion():
    """
    Verifica que la conexión a la base de datos MySQL funcione correctamente.

    Se llama una sola vez al iniciar la aplicación. Si la conexión
    es exitosa se imprime un mensaje de confirmación y se cierra
    el recurso. Si falla, se captura la excepción y se muestra
    el error en consola para facilitar la depuración.

    No retorna valores; su propósito es únicamente de validación.
    """
    try:
        conexion = conectar()
        print("Base de datos conectada")
        conexion.close()
    except Exception as error:
        print("Error de conexión:", error)


#---------------- VISTAS ----------------
def main(pagina: ft.Page):
    """
    Función principal que Flet ejecuta como entry point de la aplicación.

    Configura la ventana (título, tema, ícono) y muestra el inicio de sesión
    de la carcasa.

    Parámetros:
        pagina (ft.Page): Objeto que representa la ventana principal
                          de la aplicación Flet. Flet lo crea
                          automáticamente y lo pasa a esta función.
    """

    # Verifica la base de datos una sola vez al iniciar la app
    probar_conexion()

    # Aplica las migraciones pendientes; si falla, no se abre la carcasa
    try:
        migrar.aplicar()
    except Exception as error:
        pagina.add(ft.Text(f"Error al actualizar la base de datos: {error}", color=ft.Colors.RED))
        pagina.update()
        return

    # Configuración general
    pagina.title = titulo_ventana()

    pagina.theme_mode = ft.ThemeMode.LIGHT
    pagina.window.icon = "logo_generico.ico"

    # La carcasa pone el tema, maximiza y lleva el teclado central
    shell = Shell(pagina)
    registrar_secciones(shell)
    shell.mostrar_login()


# Inicio Flet
# ft.run arranca el loop de eventos y llama a `main` pasándole
# el objeto Page. assets_dir indica dónde están los recursos
# estáticos (imágenes, íconos, etc.) que usa la aplicación.
if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
