from typing import Callable

import flet as ft

from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, COLOR_COBRAR, FONDO, RADIO, RADIO_PANEL, TINTA, TINTA_SUAVE
from utils.confirmacion import confirmar_view

_COLORES_AVISO = {"exito": COLOR_COBRAR, "error": COLOR_BORRAR, "info": None}


def aviso(pagina: ft.Page, texto: str, tipo: str = "info",
          accion: tuple[str, Callable[[], None]] | None = None) -> None:
    """Muestra un SnackBar; tipo: "exito", "error" o "info"; accion: (texto del botón, al tocar)."""
    if tipo not in _COLORES_AVISO:
        raise ValueError(f"tipo de aviso desconocido: {tipo}")
    snack = ft.SnackBar(content=ft.Text(texto), bgcolor=_COLORES_AVISO[tipo], duration=3500,
                        persist=False)  # con botón, Flet lo dejaría fijo tapando la pantalla
    if accion:
        etiqueta, al_tocar = accion
        snack.action = ft.SnackBarAction(label=etiqueta, on_click=lambda e: al_tocar())
        snack.duration = 10000  # tiempo para alcanzar el botón
    pagina.overlay.append(snack)
    snack.open = True
    pagina.update()


def aviso_pdf(pagina: ft.Page, texto: str, ruta: str) -> None:
    """Aviso de error con el botón «Abrir PDF» (el ticket no se imprimió pero el PDF existe)."""
    from utils.generarFactura import _abrir_archivo
    aviso(pagina, texto, "error", accion=("Abrir PDF", lambda: _abrir_archivo(ruta)))


def boton_accion(texto: str, icono, al_tocar, atajo: str | None = None,
                 tipo: str = "normal") -> ft.Control:
    """Botón con icono y atajo opcional; tipo: "normal", "cobrar" o "borrar"."""
    if tipo not in ("normal", "cobrar", "borrar"):
        raise ValueError(f"tipo de botón desconocido: {tipo}")
    etiqueta = f"{texto} ({atajo})" if atajo else texto
    color_texto = ft.Colors.WHITE if tipo != "normal" else None
    fondo = {"cobrar": COLOR_COBRAR, "borrar": COLOR_BORRAR}.get(tipo)
    return ft.Button(
        content=ft.Row(
            [ft.Icon(icono, color=color_texto), ft.Text(etiqueta, color=color_texto)],
            tight=True,
        ),
        bgcolor=fondo,
        on_click=al_tocar,
    )


def panel(contenido: ft.Control, **opciones) -> ft.Container:
    """Superficie blanca con borde fino para agrupar contenido."""
    return ft.Container(**{"content": contenido, "padding": 16, "bgcolor": ft.Colors.WHITE,
                           "border": ft.Border.all(1, BORDE), "border_radius": RADIO_PANEL, **opciones})


def etiqueta(texto: str, color: str = TINTA_SUAVE, fondo: str = "#EEF1F6") -> ft.Container:
    """Píldora corta para un estado o categoría."""
    return ft.Container(ft.Text(texto, size=12, color=color, weight=ft.FontWeight.W_600),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3), bgcolor=fondo, border_radius=20)


def vacio(icono, titulo: str, detalle: str = "") -> ft.Container:
    """Mensaje para una lista sin datos."""
    return ft.Container(ft.Column(
        [ft.Icon(icono, size=40, color=BORDE), ft.Text(titulo, size=15, weight=ft.FontWeight.W_600, color=TINTA)]
        + ([ft.Text(detalle, size=13, color=TINTA_SUAVE)] if detalle else []),
        horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6, tight=True),
        alignment=ft.Alignment.CENTER, padding=32)


def boton_principal(texto: str, icono, al_tocar, color: str = AZUL, **opciones) -> ft.Button:
    """Acción principal de una pantalla o diálogo (una sola por vista). color: AZUL, COLOR_COBRAR o COLOR_BORRAR."""
    return ft.Button(texto, icon=icono, on_click=al_tocar, **{"height": 40, "style": ft.ButtonStyle(
        bgcolor={ft.ControlState.DISABLED: BORDE, ft.ControlState.DEFAULT: color},
        color={ft.ControlState.DISABLED: TINTA_SUAVE, ft.ControlState.DEFAULT: ft.Colors.WHITE},
        shape=ft.RoundedRectangleBorder(radius=RADIO)), **opciones})


def boton_icono(icono, texto: str, al_tocar, color: str = TINTA_SUAVE) -> ft.IconButton:
    """Acción de una fila: solo icono, con el texto como ayuda."""
    return ft.IconButton(icono, tooltip=texto, icon_size=20, icon_color=color, on_click=lambda e: al_tocar())


def tabla(*columnas: str, numericas=(), **opciones) -> ft.DataTable:
    """Tabla sobria: líneas finas y columnas numéricas a la derecha. Ponerla dentro de marco_tabla."""
    return ft.DataTable(
        columns=[ft.DataColumn(ft.Text(c), numeric=c in numericas) for c in columnas], rows=[], expand=True,
        column_spacing=24, horizontal_lines=ft.BorderSide(1, BORDE),
        heading_text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE), **opciones)


def marco_tabla(contenido: ft.DataTable, sin_datos: ft.Control | None = None) -> ft.Container:
    """Panel que ocupa el alto libre y se desplaza por dentro; sin_datos (ver `vacio`) va debajo de la tabla."""
    return panel(ft.Column([ft.Row([contenido])] + ([sin_datos] if sin_datos else []), scroll=ft.ScrollMode.AUTO),
                 expand=True, padding=0)


def atajo(tecla: str, texto: str) -> ft.Row:
    """Tecla dibujada con lo que hace, para las barras de atajos."""
    return ft.Row([ft.Container(ft.Text(tecla, size=12, weight=ft.FontWeight.BOLD, color=TINTA), bgcolor=ft.Colors.WHITE,
                                border=ft.Border.all(1, BORDE), border_radius=4,
                                padding=ft.Padding.symmetric(horizontal=8, vertical=3)),
                   ft.Text(texto, size=13, color=TINTA_SUAVE)], spacing=8, tight=True)


def barra_atajos(*pares: tuple[str, str]) -> ft.Container:
    """Pie de un diálogo con sus teclas: barra_atajos(("Enter", "Elegir"), ("Esc", "Cerrar"))."""
    return ft.Container(ft.Row([atajo(*p) for p in pares], spacing=24), bgcolor=FONDO,
                        padding=ft.Padding.symmetric(horizontal=24, vertical=8),
                        border=ft.Border(top=ft.BorderSide(1, BORDE)))


def dialogo(titulo: str, contenido: ft.Control, acciones: list[ft.Control], icono=None, color: str = AZUL,
            ancho: int = 440, **opciones) -> ft.AlertDialog:
    """Diálogo con el estilo común: icono en círculo, título y acciones a la derecha.
    No uses scroll con tight en `contenido`: Flet lo estira hasta llenar la ventana."""
    cabecera = [ft.Container(ft.Icon(icono, color=color, size=22), width=40, height=40, border_radius=20,
                             bgcolor=AZUL_SUAVE if color == AZUL else ft.Colors.with_opacity(0.10, color),
                             alignment=ft.Alignment.CENTER)] if icono else []
    return ft.AlertDialog(**{
        "modal": True, "bgcolor": ft.Colors.WHITE, "shape": ft.RoundedRectangleBorder(radius=RADIO_PANEL),
        "title": ft.Row([*cabecera, ft.Text(titulo, size=20, weight=ft.FontWeight.BOLD, color=TINTA)], spacing=12),
        "content": ft.Container(contenido, width=ancho), "actions": acciones,
        "actions_alignment": ft.MainAxisAlignment.END, **opciones})


class Paginador:
    """Muestra una tabla por páginas: dibujar miles de filas congela la aplicación.
    Poner `barra` en la pantalla y llamar a mostrar(elementos); hacer_fila(elemento) devuelve la DataRow."""

    def __init__(self, pagina: ft.Page, tabla: ft.DataTable, hacer_fila: Callable[[object], ft.DataRow],
                 por_pagina: int = 50):
        self._pagina, self._tabla, self._hacer_fila, self._por_pagina = pagina, tabla, hacer_fila, por_pagina
        self._elementos, self._indice = [], 0
        self._texto = ft.Text(size=13, color=TINTA_SUAVE)
        self._atras = ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Página anterior",
                                    on_click=lambda e: self.ir(self._indice - 1))
        self._adelante = ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Página siguiente",
                                       on_click=lambda e: self.ir(self._indice + 1))
        self.barra = ft.Row([self._atras, self._texto, self._adelante], visible=False, spacing=4)

    def mostrar(self, elementos) -> None:
        """Carga los elementos y pinta la primera página (sin refrescar la ventana)."""
        self._elementos = list(elementos)
        self._pintar(0)

    def ir(self, indice: int) -> None:
        self._pintar(indice)
        self._pagina.update()

    def todas_las_filas(self) -> list[ft.DataRow]:
        """Todas las filas, no solo la página visible (para exportar)."""
        return [self._hacer_fila(e) for e in self._elementos]

    def _pintar(self, indice: int) -> None:
        total = len(self._elementos)
        ultima = max(0, (total - 1) // self._por_pagina)
        self._indice = min(max(indice, 0), ultima)
        desde = self._indice * self._por_pagina
        visibles = self._elementos[desde:desde + self._por_pagina]
        self._tabla.rows = [self._hacer_fila(e) for e in visibles]
        self._texto.value = f"{desde + 1}–{desde + len(visibles)} de {total}" if total else ""
        self._atras.disabled = self._indice == 0
        self._adelante.disabled = self._indice == ultima
        self.barra.visible = total > self._por_pagina


def confirmar(pagina: ft.Page, mensaje: str, al_responder: Callable[[bool], None]) -> None:
    """Muestra el diálogo de confirmación; al_responder recibe True o False."""
    dialogo = confirmar_view(pagina, mensaje, al_responder)
    pagina.overlay.append(dialogo)
    dialogo.open = True
    pagina.update()


def celda_editable(pagina: ft.Page, producto: dict, valor, aplicar: Callable[[dict, float], None],
                   minimo_exclusivo: float | None, despues: Callable[[], None],
                   invalido: str = "Valor no válido") -> ft.DataCell:
    """Celda numérica de una fila: solo Enter aplica (aplicar y luego despues, p. ej. redibujar)."""
    from controllers.ventasController import numero_valido

    def fijar():
        if campo.data:  # ya aplicado; la fila se redibujó
            return
        numero = numero_valido(campo.value, minimo_exclusivo)
        if numero is None:
            aviso(pagina, f"{invalido} para {producto.get('nombre', 'el producto')}.", "error")
            campo.value = str(valor)
            pagina.update()
            return
        campo.data = True
        aplicar(producto, numero)
        despues()

    def soltar():
        # Sin Enter no se aplica: el campo vuelve a mostrar lo que se cobra.
        # Solo cambia este campo; redibujar la tabla aquí rompería el clic que quitó el foco.
        if campo.data or (campo.value or "").strip() == str(valor):
            return
        campo.value = str(valor)
        pagina.update()
        aviso(pagina, "Presiona Enter para aplicar el cambio.", "info")

    campo = ft.TextField(value=str(valor), width=90, dense=True,
                         on_submit=lambda e: fijar(), on_blur=lambda e: soltar())
    return ft.DataCell(campo)
