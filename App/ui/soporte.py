"""Diálogo de soporte: descarga del manual de usuario y del manual técnico."""

from pathlib import Path

import flet as ft

_CARPETA_DOCS = Path(__file__).resolve().parents[1] / "docs"
_selectores = {}  # un FilePicker por página (se agrega a pagina.services una sola vez)


def abrir_soporte(pagina: ft.Page) -> None:
    if id(pagina) not in _selectores:
        _selectores[id(pagina)] = ft.FilePicker()
        pagina.services.append(_selectores[id(pagina)])
    selector_archivos = _selectores[id(pagina)]

    def mostrar_mensaje(mensaje, color=None):
        snack = ft.SnackBar(content=ft.Text(mensaje), bgcolor=color)
        pagina.overlay.append(snack)
        snack.open = True
        pagina.update()

    async def descargar_manual(nombre_archivo, titulo):
        """Pide dónde guardar el manual de /docs; si no existe avisa."""
        ruta_manual = _CARPETA_DOCS / nombre_archivo
        if not ruta_manual.is_file():
            mostrar_mensaje(f"El archivo {nombre_archivo} aún no está disponible.", ft.Colors.RED)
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
            mostrar_mensaje(f"{titulo} descargado correctamente.", ft.Colors.GREEN)

    def cerrar(e=None):
        dialogo.open = False
        pagina.update()

    async def descargar_usuario(e=None):
        cerrar()
        await descargar_manual("Manual_de_Usuario_Sistema_POS.pdf", "Manual de usuario")

    async def descargar_tecnico(e=None):
        cerrar()
        await descargar_manual("Manual_Tecnico.pdf", "Manual técnico")

    dialogo = ft.AlertDialog(
        modal=True,
        title=ft.Text("Ayuda", weight="bold"),
        content=ft.Column(
            [
                ft.Text("Selecciona el manual que deseas consultar."),
                ft.Button("Manual de usuario", on_click=descargar_usuario),
                ft.Button("Manual técnico", on_click=descargar_tecnico),
            ],
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        actions=[ft.TextButton("Cerrar", on_click=cerrar)],
    )
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()
