import flet as ft

COLOR_COBRAR = "#2E7D32"     # verde: acciones de cobro
COLOR_BORRAR = "#C62828"     # rojo: acciones destructivas
COLOR_PENDIENTE = "#FFA000"  # ámbar: cosas por atender


def crear_tema() -> ft.Theme:
    """Tema de la app: semilla verde SENA y esquinas medianas."""
    forma = ft.RoundedRectangleBorder(radius=8)
    return ft.Theme(
        color_scheme_seed="#39A900",
        surfaces=ft.ThemeSurfaces.TONAL,  # conserva el aspecto anterior
        button_theme=ft.ButtonTheme(style=ft.ButtonStyle(shape=forma)),
        card_theme=ft.CardTheme(shape=forma),
        dialog_theme=ft.DialogTheme(shape=forma),
    )
