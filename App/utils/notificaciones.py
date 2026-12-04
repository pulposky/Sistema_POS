import flet as ft

from ui.componentes import _COLORES_AVISO  # mismos colores que `aviso`

# ============================================================================
# MÓDULO DE NOTIFICACIONES SNACKBAR
# ============================================================================
# Avisos breves (SnackBar) con icono para confirmar acciones como crear, editar
# o eliminar registros: verde con check, o rojo con alerta si es un error.
# ============================================================================


def mostrar_notificacion(pagina, mensaje, error=False):
    """Muestra un SnackBar de 3,5 s abajo: verde con check, o rojo con alerta si error=True."""
    fondo = _COLORES_AVISO["error" if error else "exito"]
    snack = ft.SnackBar(
        content=ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE if error else ft.Icons.CHECK_CIRCLE_OUTLINE,
                                color=ft.Colors.WHITE), ft.Text(mensaje, color=ft.Colors.WHITE, size=15, expand=True)],
                       spacing=12),
        bgcolor=fondo, duration=3500, persist=False)
    pagina.overlay.append(snack)
    snack.open = True
    pagina.update()
