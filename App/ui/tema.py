import flet as ft

COLOR_COBRAR = "#2E7D32"     # verde: acciones de cobro
COLOR_BORRAR = "#C62828"     # rojo: acciones destructivas
COLOR_PENDIENTE = "#FFA000"  # ámbar: cosas por atender

# Paleta y medidas comunes: las pantallas usan estas, no colores sueltos
AZUL = "#1E5AA8"          # acción principal y selección
AZUL_OSCURO = "#123B70"   # fondos de marca
AZUL_SUAVE = "#E8F0FB"    # fondo de lo seleccionado
TINTA = "#1B2430"         # texto principal
TINTA_SUAVE = "#5B6675"   # texto secundario
BORDE = "#D9E0EA"
FONDO = "#F5F7FB"
RADIO = 8                 # controles
RADIO_PANEL = 12          # paneles y tarjetas


def crear_tema() -> ft.Theme:
    """Tema de la app: semilla azul y esquinas medianas."""
    forma = ft.RoundedRectangleBorder(radius=8)
    return ft.Theme(
        color_scheme_seed="#1E5AA8",
        surfaces=ft.ThemeSurfaces.TONAL,  # conserva el aspecto anterior
        button_theme=ft.ButtonTheme(style=ft.ButtonStyle(shape=forma)),
        card_theme=ft.CardTheme(shape=forma),
        dialog_theme=ft.DialogTheme(shape=forma),
    )
