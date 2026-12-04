"""Diálogo de soporte: descarga del manual de usuario y del manual técnico."""

from pathlib import Path

import flet as ft

from ui.componentes import aviso, dialogo
from ui.tema import AZUL, BORDE, RADIO, TINTA, TINTA_SUAVE

_CARPETA_DOCS = Path(__file__).resolve().parents[1] / "docs"
_selectores = {}  # un FilePicker por página (se agrega a pagina.services una sola vez)


def abrir_soporte(pagina: ft.Page) -> None:
    if id(pagina) not in _selectores:
        _selectores[id(pagina)] = ft.FilePicker()
        pagina.services.append(_selectores[id(pagina)])
    selector_archivos = _selectores[id(pagina)]

    async def descargar_manual(nombre_archivo, titulo):
        """Pide dónde guardar el manual de /docs; si no existe avisa."""
        ruta_manual = _CARPETA_DOCS / nombre_archivo
        if not ruta_manual.is_file():
            aviso(pagina, f"El archivo {nombre_archivo} aún no está disponible.", "error")
            return
        contenido = ruta_manual.read_bytes()
        destino = await selector_archivos.save_file(
            dialog_title=f"Guardar {titulo}",
            file_name=nombre_archivo,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["txt"],
            src_bytes=contenido,
        )
        # En escritorio Flet devuelve la ruta elegida; en web src_bytes ya descarga.
        if destino:
            Path(destino).write_bytes(contenido)
            aviso(pagina, f"{titulo} descargado correctamente.", "exito")

    def cerrar(e=None):
        ventana.open = False
        pagina.update()

    async def descargar_usuario(e=None):
        cerrar()
        await descargar_manual("Manual_de_Usuario_Sistema_POS.pdf", "Manual de usuario")

    async def descargar_tecnico(e=None):
        cerrar()
        await descargar_manual("Manual_Tecnico.pdf", "Manual técnico")

    def opcion(icono, titulo, detalle, al_tocar):
        return ft.Container(ft.Row([ft.Icon(icono, color=AZUL, size=28),
                                    ft.Column([ft.Text(titulo, size=16, weight=ft.FontWeight.W_600, color=TINTA),
                                               ft.Text(detalle, size=13, color=TINTA_SUAVE)], spacing=0, expand=True),
                                    ft.Icon(ft.Icons.DOWNLOAD, color=TINTA_SUAVE)], spacing=12),
                            padding=ft.Padding.symmetric(horizontal=16, vertical=12), ink=True, border_radius=RADIO,
                            border=ft.Border.all(1, BORDE), on_click=al_tocar)

    ventana = dialogo(
        "Ayuda", ft.Column([opcion(ft.Icons.MENU_BOOK, "Manual de usuario", "Cómo vender, cobrar y cerrar la caja.", descargar_usuario),
                            opcion(ft.Icons.BUILD_CIRCLE_OUTLINED, "Manual técnico", "Instalación, base de datos y soporte.", descargar_tecnico)],
                           spacing=12),
        [ft.TextButton("Cerrar (Esc)", on_click=cerrar)], ft.Icons.HELP_OUTLINE, ancho=420)
    ventana.al_teclado = lambda e: cerrar() if e.key == "Escape" else None
    pagina.overlay.append(ventana)
    ventana.open = True
    pagina.update()
