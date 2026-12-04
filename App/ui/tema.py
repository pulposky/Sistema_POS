import flet as ft

COLOR_COBRAR = "#2E7D32"     # verde: acciones de cobro
COLOR_BORRAR = "#C62828"     # rojo: acciones destructivas
COLOR_PENDIENTE = "#FFA000"  # ámbar: cosas por atender

# Colores de marca que el dueño puede elegir (Admin > Negocio): todos dan texto blanco con contraste >= 4.5:1
PALETA_MARCA = [("Azul", "#1E5AA8"), ("Índigo", "#3949AB"), ("Petróleo", "#0F5C7A"), ("Turquesa", "#00796B"),
                ("Cielo", "#0277BD"), ("Café", "#6D4C41"), ("Pizarra", "#455A64"), ("Naranja", "#A84300")]
COLOR_MARCA_BASE = "#1E5AA8"


def _rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _hex(c) -> str:
    return "#%02X%02X%02X" % tuple(round(v) for v in c)


def derivados(base: str) -> tuple[str, str, str]:
    """(AZUL, AZUL_OSCURO, AZUL_SUAVE) a partir del color de marca; el base de siempre si no es una paleta válida."""
    if str(base).upper() == COLOR_MARCA_BASE:
        return COLOR_MARCA_BASE, "#123B70", "#E8F0FB"  # los de siempre, al pixel
    try:
        r, g, b = _rgb(base)
    except Exception:
        return derivados(COLOR_MARCA_BASE)
    oscuro = _hex((r * .65, g * .65, b * .65))
    suave = _hex((255 - (255 - r) * .08, 255 - (255 - g) * .08, 255 - (255 - b) * .08))
    return base.upper(), oscuro, suave


def _color_guardado() -> str:
    """El color de la configuración si es uno de la paleta; si no (o sin base de datos), el actual."""
    try:
        from models import configModel
        guardado = str(configModel.obtener("color_marca", "") or "").strip().upper()
    except Exception:
        return COLOR_MARCA_BASE
    return guardado if guardado in [c for _, c in PALETA_MARCA] else COLOR_MARCA_BASE


# Paleta y medidas comunes: las pantallas usan estas, no colores sueltos. Se calculan al importar: un cambio
# de color se ve al reiniciar el POS.
AZUL, AZUL_OSCURO, AZUL_SUAVE = derivados(_color_guardado())  # acción principal y selección, fondos de marca, fondo de lo seleccionado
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
        color_scheme_seed=AZUL,
        surfaces=ft.ThemeSurfaces.TONAL,  # conserva el aspecto anterior
        button_theme=ft.ButtonTheme(style=ft.ButtonStyle(shape=forma)),
        card_theme=ft.CardTheme(shape=forma),
        dialog_theme=ft.DialogTheme(shape=forma),
    )
