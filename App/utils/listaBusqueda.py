"""Búsqueda con resultados en filas grandes: la comparten los diálogos de cliente y de proveedor.
El campo busca 250 ms después de la última tecla; ↑/↓ marcan una fila (siempre a la vista) y Enter elige."""

import asyncio
from typing import Callable

import flet as ft

from ui.componentes import atajo, vacio
from ui.tema import AZUL, BORDE, COLOR_BORRAR, FONDO, RADIO, RADIO_PANEL, TINTA, TINTA_SUAVE

ALTO_FILA = 60
TOPE = 50  # filas dibujadas como máximo
BORDE_CAMPO = {
    ft.ControlState.DEFAULT: ft.OutlineInputBorder(border_radius=RADIO, side=ft.BorderSide(1, BORDE)),
    ft.ControlState.FOCUSED: ft.OutlineInputBorder(border_radius=RADIO, side=ft.BorderSide(2, AZUL)),
}


class ListaBusqueda:
    """`contenido` es lo que se pone en el diálogo. buscar(texto) -> lista de dicts (puede lanzar);
    columnas: [(título, ancho)] con ancho None para la principal; celdas(item) -> un valor por columna;
    al_elegir(item) corre con Enter o al tocar una fila."""

    def __init__(self, pagina: ft.Page, buscar: Callable[[str], list], columnas: list[tuple[str, int | None]],
                 celdas: Callable[[dict], tuple], al_elegir: Callable[[dict], None], al_cerrar: Callable[[], None],
                 hint: str, inicial: tuple[str, str], sin_resultados: str, icono=ft.Icons.SEARCH, minimo: int = 1):
        self._pagina, self._buscar, self._columnas, self._celdas = pagina, buscar, columnas, celdas
        self._al_elegir, self._hint, self._inicial, self._sin_resultados = al_elegir, hint, inicial, sin_resultados
        self._icono, self._minimo = icono, minimo
        self.encontrados: list[dict] = []
        self.marcada = 0
        self._pendiente = None
        self._ultimo = None  # texto de la última búsqueda ya pintada; tras un error queda None y Enter reintenta
        self.campo = ft.TextField(hint_text=hint, prefix_icon=ft.Icons.SEARCH, text_size=22, border=BORDE_CAMPO,
                                  expand=True, autofocus=True, ignore_up_down_keys=True,
                                  on_change=lambda e: self._programar(), on_submit=lambda e: self.elegir())
        self._conteo = ft.Text("", size=14, color=TINTA_SUAVE)
        self._lista = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=0, expand=True)
        self._estado = ft.Container(expand=True, alignment=ft.Alignment.CENTER)
        self._encabezado = ft.Container(
            ft.Row([ft.Text(t, size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE,
                            **({"width": a, "text_align": ft.TextAlign.LEFT} if a else {"expand": True}))
                    for t, a in columnas] + [ft.Container(width=24)], spacing=12),
            bgcolor=FONDO, padding=ft.Padding.symmetric(horizontal=24, vertical=8))
        self.contenido = ft.Column([
            ft.Container(ft.Row([self.campo, self._conteo,
                                 ft.IconButton(ft.Icons.CLOSE, icon_color=TINTA_SUAVE, tooltip="Cerrar (Esc)",
                                               on_click=lambda e: al_cerrar())], spacing=16),
                         padding=ft.Padding.only(left=24, top=16, right=16, bottom=16)),
            self._encabezado, self._lista, self._estado], spacing=0, expand=True)
        self._pintar_todo([], "")

    # ---- búsqueda ----

    def _programar(self) -> None:
        if self._pendiente:
            self._pendiente.cancel()
        self._pendiente = self._pagina.run_task(self._buscar_tarde)

    def _consultar(self, texto: str):
        """Resultados para el texto, o la excepción si no se pudo consultar."""
        if len(texto) < self._minimo:
            return []
        try:
            return list(self._buscar(texto))
        except Exception as err:
            print(f"Error en la búsqueda: {err}")
            return err

    async def _buscar_tarde(self) -> None:
        texto = self.campo.value.strip()
        await asyncio.sleep(0.25)
        encontrados = await asyncio.to_thread(self._consultar, texto)
        if self.campo.value.strip() == texto:  # el usuario no siguió escribiendo
            self.mostrar(encontrados, texto)

    def poner_al_dia(self) -> None:
        """Si aún no corrió la búsqueda del texto actual, la hace ya: nunca se elige un resultado viejo."""
        texto = self.campo.value.strip()
        if texto != self._ultimo:
            if self._pendiente:
                self._pendiente.cancel()
                self._pendiente = None
            self.mostrar(self._consultar(texto), texto)

    def mostrar(self, encontrados, texto: str) -> None:
        fallo = isinstance(encontrados, Exception)
        self._ultimo = None if fallo else texto
        self._pintar_todo([] if fallo else encontrados[:TOPE], texto, fallo)
        self._pagina.update()
        if self.encontrados:
            self._pagina.run_task(self._mostrar_fila, 0)

    def _pintar_todo(self, encontrados: list, texto: str, fallo: bool = False) -> None:
        self.encontrados, self.marcada = encontrados, 0
        if fallo:
            mensaje = (ft.Icons.CLOUD_OFF, "No se pudo consultar",
                       "Revisa la conexión con la base de datos y presiona Enter para reintentar.")
        elif len(texto) >= self._minimo:
            mensaje = (ft.Icons.SEARCH_OFF, f"Nada coincide con «{texto}»", self._sin_resultados)
        else:
            mensaje = (self._icono, *self._inicial)
        self._estado.content = vacio(*mensaje)
        self._lista.controls = [self._fila(i, item) for i, item in enumerate(encontrados)]
        for i in range(len(encontrados)):
            self._colorear(i)
        n = len(encontrados)
        self._conteo.value = "" if not n else f"Primeros {n}" if n >= TOPE else "1 resultado" if n == 1 else f"{n} resultados"
        self._encabezado.visible = self._lista.visible = n > 0
        self._estado.visible = not n

    # ---- filas ----

    def _fila(self, pos: int, item: dict) -> ft.Container:
        textos = []
        for i, ((_, ancho), valor) in enumerate(zip(self._columnas, self._celdas(item))):
            textos.append(ft.Text(str(valor or ("Sin nombre" if i == 0 else "—")), size=18 if i == 0 else 15,
                                  weight=ft.FontWeight.W_600 if i == 0 else None, data=TINTA if i == 0 else TINTA_SUAVE,
                                  max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                                  **({"width": ancho} if ancho else {"expand": True})))
        flecha = ft.Icon(ft.Icons.KEYBOARD_RETURN, color=ft.Colors.WHITE, size=20, opacity=0)
        return ft.Container(ft.Row([*textos, ft.Container(flecha, width=24)], spacing=12), data=(textos, flecha),
                            height=ALTO_FILA, ink=True, padding=ft.Padding.symmetric(horizontal=24),
                            border=ft.Border(bottom=ft.BorderSide(1, BORDE)), on_click=lambda e: self.elegir(pos))

    def _colorear(self, pos: int) -> None:
        fila, marcada = self._lista.controls[pos], pos == self.marcada
        fila.bgcolor = AZUL if marcada else None
        textos, flecha = fila.data
        for t in textos:
            t.color = ft.Colors.WHITE if marcada else t.data
        flecha.opacity = 1 if marcada else 0

    def marcar(self, pos: int) -> None:
        """Marca otra fila y la deja a la vista; solo cambia y envía las dos filas afectadas."""
        if not self.encontrados:
            return
        pos = max(0, min(pos, len(self.encontrados) - 1))
        if pos == self.marcada:
            return
        antes, self.marcada = self.marcada, pos
        self._colorear(antes)
        self._colorear(pos)
        self._pagina.update(self._lista.controls[antes], self._lista.controls[pos])
        self._pagina.run_task(self._mostrar_fila, pos)

    def mover(self, paso: int) -> None:
        self.marcar(self.marcada + paso)

    async def _mostrar_fila(self, pos: int) -> None:
        try:  # deja dos filas de contexto por encima
            await self._lista.scroll_to(offset=max(0, pos - 2) * ALTO_FILA, duration=100)
        except Exception:
            pass  # el diálogo se cerró o no hay scroll

    async def enfocar(self) -> None:
        await self.campo.focus()

    def volver(self) -> None:
        """Al regresar de otra vista: foco en el campo y la fila marcada a la vista."""
        self._pagina.run_task(self.enfocar)
        self._pagina.run_task(self._mostrar_fila, self.marcada)

    # ---- elegir ----

    def elegido(self) -> dict | None:
        """La fila marcada (con la búsqueda al día)."""
        self.poner_al_dia()
        return self.encontrados[self.marcada] if self.encontrados else None

    def elegir(self, pos: int | None = None) -> None:
        if pos is not None:
            self.marcar(pos)
        item = self.elegido()
        if item is not None:
            self._al_elegir(item)

    def reemplazar(self, item: dict) -> None:
        """Cambia el elemento marcado (tras editarlo) y redibuja la lista."""
        self.encontrados[self.marcada] = item
        marcada = self.marcada
        self._pintar_todo(self.encontrados, self.campo.value.strip())
        self.marcada = marcada
        self._colorear(marcada)


def marco_busqueda(pagina: ft.Page, etiqueta: str, cuerpo: list[ft.Control], pie: ft.Container,
                   proporcion: float = 0.7) -> ft.AlertDialog:
    """Diálogo sin título ni acciones que ocupa `proporcion` de la ventana; `pie` es la barra de atajos."""
    ancho = int((getattr(pagina, "width", None) or 1100) * proporcion)
    alto = int((getattr(pagina, "height", None) or 800) * 0.75)
    return ft.AlertDialog(
        semantics_label=etiqueta, bgcolor=ft.Colors.WHITE, content_padding=0, actions_padding=0,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS, shape=ft.RoundedRectangleBorder(radius=RADIO_PANEL),
        content=ft.Column([*cuerpo, pie], height=alto, width=ancho, spacing=0))


def fila_error() -> tuple[ft.Container, Callable[[str], None]]:
    """Franja de error del diálogo (oculta) y la función que la muestra con un texto; "" la oculta."""
    texto = ft.Text("", size=14, weight=ft.FontWeight.W_600, color=COLOR_BORRAR)
    franja = ft.Container(ft.Row([ft.Icon(ft.Icons.ERROR_OUTLINE, color=COLOR_BORRAR, size=20), texto], spacing=8,
                                 alignment=ft.MainAxisAlignment.CENTER), padding=8, visible=False)

    def mostrar(mensaje: str = "") -> None:
        texto.value, franja.visible = mensaje, bool(mensaje)
    return franja, mostrar


def poner_atajos(barra: ft.Container, *pares: tuple[str, str]) -> None:
    """Cambia las teclas de la barra (la de `barra_atajos`) según la fase; Esc siempre cierra."""
    barra.content.controls = [atajo(*p) for p in (*pares, ("Esc", "Cerrar"))]
