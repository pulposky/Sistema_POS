"""Admin > Impresión: la impresora de este computador y el diseño del ticket, con vista previa."""

import flet as ft

from models import configModel
from ui.componentes import etiqueta, panel
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, FONDO, RADIO, TINTA, TINTA_SUAVE
from utils import impresora
from utils.generarFactura import _buscar_impresora_xprinter, _crear_texto_ticket
from utils.marca import logo_ui

_OPCIONES = {
    "logo": "Logo del negocio", "nit": "NIT", "direccion": "Dirección", "telefono": "Teléfono", "cliente": "Cliente",
    "cajero": "Quién atendió", "codigo": "Código de cada producto", "total_grande": "Total en letra grande",
    "cortar": "Cortar el papel al final",
}
_MUESTRA = dict(
    id_factura=125, fecha_actual="03/12/2026 10:30 AM", etiqueta_documento="Factura",
    titulo_documento="FACTURA DE VENTA", nombre_cliente="Consumidor final", doc_cliente="-", nombre_usuario="Cajero 1",
    metodo_pago_txt="Efectivo", total=47000, dinero_recibido=50000, cambio=3000, mostrar_precios=True, es_mixto=False,
    productos=[{"id": 1, "nombre": "Bisagra cierre lento 110°", "cantidad": 3, "unidad": "UND", "precio": 9500, "subtotal": 28500},
               {"id": 2, "nombre": "Pintura blanca galón", "cantidad": 1, "unidad": "UND", "precio": 18500, "subtotal": 18500}])


class Impresion:
    """Controles de la sección. `contenido` va en el panel; cargar() lee las impresoras y la configuración."""

    def __init__(self, pagina: ft.Page, notificar):
        self._pagina, self._notificar = pagina, notificar
        self._nombre, self._cargado, self._impresoras = "", False, []
        self._lista = ft.Column(spacing=8)
        self._papel = ft.Dropdown(label="Papel", width=340, on_select=self._pintar, options=[
            ft.dropdown.Option(key=c, text=t) for c, t in impresora.PAPELES.items()])
        self._mensaje = ft.TextField(label="Mensaje final", max_length=80, on_change=self._pintar)
        self._pie = ft.TextField(label="Otras líneas al final (horario, redes, garantía...)", multiline=True,
                                 min_lines=2, max_lines=4, on_change=self._pintar)
        self._casillas = {c: ft.Checkbox(label=t, on_change=self._pintar) for c, t in _OPCIONES.items()}
        self._logo = ft.Image(src=logo_ui(), width=110, height=110, fit=ft.BoxFit.CONTAIN)
        self._texto = ft.Column(spacing=0, tight=True)
        self._hoja = ft.Container(
            ft.Column([self._logo, self._texto], horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
            bgcolor=ft.Colors.WHITE, border=ft.Border.all(1, BORDE), padding=16)

        def titulo(texto, ayuda):
            return ft.Column([ft.Text(texto, size=15, weight=ft.FontWeight.BOLD, color=TINTA),
                              ft.Text(ayuda, size=13, color=TINTA_SUAVE)], spacing=0)

        self.contenido = ft.Row([
            ft.Column([
                panel(ft.Column([
                    titulo("Impresora", f"Solo para este computador ({impresora.EQUIPO}). Cada caja elige la suya."),
                    self._lista, self._papel], spacing=12)),
                panel(ft.Column([
                    titulo("Diseño del ticket", "Igual en todas las cajas. Los datos del negocio se cambian en Negocio."),
                    ft.Row([ft.Container(c, width=230) for c in self._casillas.values()], wrap=True, spacing=8, run_spacing=0),
                    self._mensaje, self._pie], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
            ], expand=3, spacing=12, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            ft.Container(ft.Column([ft.Text("Vista previa", size=13, color=TINTA_SUAVE), self._hoja],
                                   horizontal_alignment=ft.CrossAxisAlignment.CENTER, scroll=ft.ScrollMode.AUTO),
                         expand=2, bgcolor=FONDO, border=ft.Border.all(1, BORDE), border_radius=RADIO, padding=16,
                         alignment=ft.Alignment.TOP_CENTER),
        ], expand=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def cargar(self) -> None:
        """Relee las impresoras siempre; el diseño solo la primera vez, para no borrar lo que se está cambiando."""
        try:
            self._impresoras = impresora.instaladas()
        except Exception as err:
            print(f"No se pudieron leer las impresoras: {err}")
            self._notificar(self._pagina, "Windows no entregó la lista de impresoras.", error=True)
        if not self._cargado:
            if not configModel.cargada():
                raise ConnectionError("sin conexión a la base de datos")
            self._nombre, self._papel.value = impresora.de_este_equipo()
            guardado = impresora.diseno()
            self._mensaje.value, self._pie.value = guardado["mensaje"], guardado["pie"]
            for clave, casilla in self._casillas.items():
                casilla.value = guardado[clave]
            self._cargado = True
        self._logo.src = logo_ui()
        self._pintar()

    def _diseno(self) -> dict:
        return {"mensaje": (self._mensaje.value or "").strip(), "pie": (self._pie.value or "").strip(),
                "papel": self._papel.value or "58", **{c: bool(casilla.value) for c, casilla in self._casillas.items()}}

    def _elegir(self, nombre: str) -> None:
        self._nombre = nombre
        self._pintar()

    def _opcion(self, nombre: str, texto: str, marcas: list) -> ft.Container:
        elegida = nombre == self._nombre
        return ft.Container(
            ft.Row([ft.Icon(ft.Icons.RADIO_BUTTON_CHECKED if elegida else ft.Icons.RADIO_BUTTON_UNCHECKED,
                            color=AZUL if elegida else TINTA_SUAVE, size=20),
                    ft.Text(texto, size=14, color=TINTA, weight=ft.FontWeight.W_600 if elegida else None, expand=True),
                    *marcas], spacing=8),
            padding=ft.Padding.symmetric(horizontal=12, vertical=10), border_radius=RADIO,
            border=ft.Border.all(1, AZUL if elegida else BORDE), bgcolor=AZUL_SUAVE if elegida else None,
            on_click=lambda e: self._elegir(nombre))

    def _pintar(self, e=None) -> None:
        opciones = [self._opcion("", "Automática (busca una XPrinter)", [])]
        for p in self._impresoras:
            marcas = [etiqueta(t, c) for si, t, c in (
                (p["predeterminada"], "Predeterminada de Windows", TINTA_SUAVE),
                (p["virtual"], "Virtual: al vender se ofrece el PDF", TINTA_SUAVE),
                (p["desconectada"], "Desconectada", COLOR_BORRAR)) if si]
            opciones.append(self._opcion(p["nombre"], p["nombre"], marcas))
        if self._nombre and self._nombre not in [p["nombre"] for p in self._impresoras]:
            opciones.append(self._opcion(self._nombre, self._nombre, [etiqueta("Ya no está instalada", COLOR_BORRAR)]))
        self._lista.controls = opciones

        estilo = self._diseno()
        self._logo.visible = estilo["logo"]
        self._texto.controls = [
            ft.Text(linea or " ", font_family="Consolas", size=13, color=ft.Colors.BLACK, no_wrap=True,
                    weight=ft.FontWeight.BOLD if estilo["total_grande"] and linea.startswith("TOTAL:") else None)
            for linea in _crear_texto_ticket(**_MUESTRA, diseno=estilo).rstrip().split("\r\n")]
        self._pagina.update()

    def guardar(self, e=None) -> None:
        if not self._cargado:  # lo que se ve son valores por defecto: guardarlos borraría los de todas las cajas
            self._notificar(self._pagina, "No se leyó la configuración. Toca Recargar (F5) y vuelve a intentar.", error=True)
            return
        try:
            estilo = self._diseno()
            impresora.guardar(self._nombre, estilo["papel"], estilo)
        except Exception as err:
            print(f"No se pudo guardar la impresión: {err}")
            self._notificar(self._pagina, "No se pudo guardar (¿base de datos sin conexión?).", error=True)
            return
        self._notificar(self._pagina, "Impresora y ticket guardados.")

    def probar(self, e=None) -> None:
        """Imprime el ticket de la vista previa con lo que hay en pantalla, aunque no esté guardado."""
        estilo, nombre = self._diseno(), self._nombre
        texto = _crear_texto_ticket(**_MUESTRA, diseno=estilo)

        def imprimir():  # en otro hilo: una impresora virtual abre su ventana y congelaría el POS
            destino = nombre or _buscar_impresora_xprinter()
            if impresora.imprimir(texto, destino, estilo, virtual=True):
                self._notificar(self._pagina, f"Prueba enviada a {destino}.")
            else:
                self._notificar(self._pagina, f"No se pudo imprimir en {destino}. Revisa que esté encendida.", error=True)
        self._pagina.run_thread(imprimir)
