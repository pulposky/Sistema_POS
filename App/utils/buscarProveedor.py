import flet as ft

from models.comprasModel import buscar_proveedor
from ui.componentes import barra_atajos
from utils.listaBusqueda import ListaBusqueda, marco_busqueda, poner_atajos

# Búsqueda de proveedores: busca mientras se escribe, por nombre. ↑/↓ marcan, Enter elige y cierra, Esc cierra.
# La carcasa (ui/shell.py) le pasa el teclado mientras está abierto (dialog.al_teclado).


def buscar_proveedor_view(pagina: ft.Page, mostrar_proveedor_seleccionado):
    """Diálogo de búsqueda de proveedores; mostrar_proveedor_seleccionado(dict) recibe el elegido."""
    cerrado = False

    def elegir(proveedor):
        mostrar_proveedor_seleccionado(proveedor)
        cancelar()

    def cancelar(e=None):
        nonlocal cerrado
        if cerrado:
            return
        cerrado = True
        dialog.open = False
        pagina.update()

    lista = ListaBusqueda(
        pagina, buscar_proveedor, [("Proveedor", None), ("Código", 120)],
        lambda p: (p.get("nombre"), p.get("id_proveedor")), elegir, cancelar, "Buscar proveedor por nombre",
        ("Escribe para buscar un proveedor", "Por nombre; no importan las mayúsculas."),
        "Prueba con otro nombre.", ft.Icons.STOREFRONT)
    barra = barra_atajos()
    poner_atajos(barra, ("↑ ↓", "Moverse"), ("Enter", "Elegir"))

    def teclado(e: ft.KeyboardEvent):
        if e.key == "Escape":
            cancelar()
        elif e.key in ("Arrow Down", "Arrow Up"):
            lista.mover(1 if e.key == "Arrow Down" else -1)

    dialog = marco_busqueda(pagina, "Buscar proveedor", [lista.contenido], barra, 0.55)
    dialog.on_dismiss = cancelar
    dialog.al_teclado = teclado  # la carcasa enruta el teclado (ui/shell.py)
    return dialog
