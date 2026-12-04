"""
Piezas comunes de las pantallas donde se arma un documento (Vender, Compras, Remisiones).

Misma estructura en todas: buscador o título arriba, barra de acciones con su tecla,
pestañas de documentos en espera, tabla de líneas a todo el ancho y panel de resumen a la derecha.
"""

from datetime import datetime

import flet as ft

from ui.componentes import boton_icono, celda_editable, etiqueta, panel, vacio
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, FONDO, RADIO, TINTA, TINTA_SUAVE

ROJO_SUAVE = "#FDECEA"
ANCHO_PANEL = 320


def boton_tecla(texto: str, icono, al_tocar, atajo: str | None, tipo: str = "normal") -> ft.Control:
    """Botón de la barra de acciones con su tecla dibujada; tipo: "normal", "discreto" o "borrar"."""
    color = COLOR_BORRAR if tipo == "borrar" else (TINTA_SUAVE if tipo == "discreto" else AZUL)
    tecla = [ft.Container(ft.Text(atajo, size=11, weight=ft.FontWeight.BOLD, color=TINTA_SUAVE), bgcolor=FONDO,
                          border=ft.Border.all(1, BORDE), border_radius=4,
                          padding=ft.Padding.symmetric(horizontal=6, vertical=1))] if atajo else []
    contenido = ft.Row([ft.Icon(icono, size=18, color=color),
                        ft.Text(texto, size=14, weight=ft.FontWeight.W_600 if tipo == "normal" else ft.FontWeight.W_500,
                                color=COLOR_BORRAR if tipo == "borrar" else TINTA), *tecla], spacing=8, tight=True)
    estilo = ft.ButtonStyle(bgcolor=ft.Colors.WHITE, shape=ft.RoundedRectangleBorder(radius=RADIO),
                            side=ft.BorderSide(1, BORDE if tipo == "normal" else ft.Colors.TRANSPARENT))
    return ft.Button(content=contenido, on_click=al_tocar, height=40, style=estilo)


def barra_acciones(*controles: ft.Control) -> ft.Row:
    return ft.Row(list(controles), wrap=True, spacing=8, run_spacing=8)


def pestana(titulo: str, detalle: str, icono, activa: bool, al_tocar) -> ft.Container:
    """Pestaña de un documento: título y una línea de detalle (cliente, total, hora)."""
    return ft.Container(
        ft.Row([ft.Icon(icono, size=20, color=AZUL if activa else TINTA_SUAVE),
                ft.Column([ft.Text(titulo, size=14, weight=ft.FontWeight.W_600, color=TINTA, max_lines=1,
                                   overflow=ft.TextOverflow.ELLIPSIS),
                           ft.Text(detalle, size=12, color=TINTA_SUAVE, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                          spacing=0, tight=True)], spacing=8, tight=True),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6), border_radius=RADIO,
        bgcolor=AZUL_SUAVE if activa else ft.Colors.WHITE, border=ft.Border.all(1, AZUL if activa else BORDE),
        on_click=al_tocar, ink=True)


def hora_en_espera(doc: dict) -> str:
    """Hora en que el documento empezó a esperar (se anota la primera vez que se pinta en espera)."""
    return doc.setdefault("en_espera_desde", datetime.now()).strftime("%H:%M")


def fila_dato(rotulo: str, valor: ft.Text) -> ft.Row:
    return ft.Row([ft.Text(rotulo, size=14, color=TINTA_SUAVE), valor], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)


def boton_tercero(rotulo: str, nombre: ft.Text, icono, al_tocar, atajo: str) -> ft.Control:
    """Cliente o proveedor como botón: se ve quién es y se toca para cambiarlo."""
    return ft.OutlinedButton(
        content=ft.Row([ft.Icon(icono, color=AZUL, size=22),
                        ft.Column([ft.Text(f"{rotulo} ({atajo})", size=12, color=TINTA_SUAVE), nombre],
                                  spacing=0, tight=True, expand=True),
                        ft.Icon(ft.Icons.EDIT_OUTLINED, size=18, color=TINTA_SUAVE)], spacing=12),
        on_click=al_tocar, height=56,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=RADIO), side=ft.BorderSide(1, BORDE),
                             padding=ft.Padding.symmetric(horizontal=12)))


def panel_resumen(*controles: ft.Control) -> ft.Container:
    return panel(ft.Column(list(controles), spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                           scroll=ft.ScrollMode.AUTO), width=ANCHO_PANEL)


def marco_lineas(tabla: ft.DataTable, sin_datos: ft.Control) -> ft.Container:
    """Tabla de líneas a todo el ancho; si no cabe, se desplaza de lado en vez de cortarse."""
    return panel(ft.Column([ft.Row([tabla], scroll=ft.ScrollMode.AUTO), sin_datos], scroll=ft.ScrollMode.AUTO),
                 expand=True, padding=0)


def carrito_vacio(titulo: str, detalle: str) -> ft.Container:
    return vacio(ft.Icons.SHOPPING_CART_OUTLINED, titulo, detalle)


def celda_producto(nombre: str, codigo: str, falta: str | None = None) -> ft.DataCell:
    """Nombre grande, código en segundo plano y, si se vende sin stock, una etiqueta clara."""
    segunda = [ft.Text(codigo, size=12, color=TINTA_SUAVE)]
    if falta:
        segunda.append(etiqueta(falta, COLOR_BORRAR, ROJO_SUAVE))
    return ft.DataCell(ft.Container(ft.Column(
        [ft.Text(nombre, size=15, weight=ft.FontWeight.W_600, color=TINTA, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
         ft.Row(segunda, spacing=8)], spacing=2, tight=True), width=230, padding=ft.Padding.symmetric(vertical=6)))


def celda_cantidad(pagina, producto, valor, aplicar, despues, invalido: str = "Valor no válido") -> ft.DataCell:
    """Cantidad con − y +; el campo del medio (Enter aplica) es el control hijo 1 de la fila."""
    campo = celda_editable(pagina, producto, valor, aplicar, 0, despues, invalido).content
    campo.width, campo.text_align = 64, ft.TextAlign.CENTER

    def paso(delta):
        nueva = float(producto["cantidad"]) + delta
        if nueva > 0:
            aplicar(producto, nueva)
            despues()

    menos = boton_icono(ft.Icons.REMOVE, "Una menos", lambda: paso(-1), TINTA)
    menos.disabled = float(producto["cantidad"]) <= 1
    return ft.DataCell(ft.Row([menos, campo, boton_icono(ft.Icons.ADD, "Una más", lambda: paso(1), TINTA)],
                              spacing=0, tight=True))


def celda_dinero(valor: float, fuerte: bool = False) -> ft.DataCell:
    return ft.DataCell(ft.Text(f"${float(valor):,.2f}", size=15 if fuerte else 14,
                               weight=ft.FontWeight.BOLD if fuerte else None, color=TINTA))


def celda_quitar(al_tocar) -> ft.DataCell:
    return ft.DataCell(boton_icono(ft.Icons.DELETE_OUTLINE, "Quitar línea", al_tocar, COLOR_BORRAR))


def panel_datos(contenido: ft.Control) -> ft.Container:
    """Agrupa los datos propios del documento (fecha, motivo...)."""
    return panel(contenido, padding=12)
