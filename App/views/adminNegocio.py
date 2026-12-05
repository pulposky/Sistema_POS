"""Admin > Negocio: datos, apariencia y reglas de venta, con vista previa en vivo (cabecera y login)."""

import os
import shutil

import flet as ft

from models import configModel
from ui.componentes import panel
from ui.tema import BORDE, COLOR_PENDIENTE, FONDO, PALETA_MARCA, RADIO, RADIO_PANEL, TINTA, TINTA_SUAVE, derivados
from utils.marca import LOGO_NEGOCIO, logo_ui, ruta_logo_guardado, titulo_ventana
from utils.metodoPago import METODOS

_DATOS = {  # clave en pos_config: (texto del campo, ayuda)
    "nombre_negocio": "Nombre del negocio", "eslogan": "Eslogan", "nit": "NIT", "direccion": "Dirección", "ciudad": "Ciudad",
    "telefono": "Teléfono", "whatsapp": "WhatsApp", "correo": "Correo", "red_social": "Página o red social"}
_ENTEROS = {  # clave: (texto, mínimo, máximo)
    "dias_vigencia_cotizacion": ("Días de vigencia de las cotizaciones", 1, 365),
    "umbral_stock_bajo": ("Avisar stock bajo desde (unidades)", 0, 99999)}


def _titulo(texto, ayuda=""):
    return ft.Column([ft.Text(texto, size=15, weight=ft.FontWeight.BOLD, color=TINTA),
                      *([ft.Text(ayuda, size=13, color=TINTA_SUAVE)] if ayuda else [])], spacing=0)


class Negocio:
    """`contenido` va en el panel; cargar() lee la configuración; guardar() la escribe."""

    def __init__(self, pagina: ft.Page, notificar, elegir_archivo, avisar_error):
        """elegir_archivo: corrutina que devuelve la ruta de la imagen elegida o None."""
        self._pagina, self._notificar, self._elegir_archivo, self._avisar_error = pagina, notificar, elegir_archivo, avisar_error
        self.cargado = False
        self._logo_nuevo = None  # ruta del logo elegido; se copia al guardar
        self._color = PALETA_MARCA[0][1]
        self._campos = {c: ft.TextField(label=t, on_change=self._pintar, max_length=80) for c, t in _DATOS.items()}
        self._bienvenida = ft.TextField(label="Mensaje de bienvenida del login", max_length=60, on_change=self._pintar,
                                        hint_text="Punto de venta")
        self._enteros = {c: ft.TextField(label=t, keyboard_type=ft.KeyboardType.NUMBER, width=300, max_length=5,
                                         on_change=self._pintar) for c, (t, _, _) in _ENTEROS.items()}
        self._metodo = ft.Dropdown(label="Método de pago al cobrar", width=300, options=[
            ft.dropdown.Option(key=valor, text=nombre) for valor, nombre, _ in METODOS])
        self._vista_logo = ft.Image(src=logo_ui(), width=96, height=96, fit=ft.BoxFit.CONTAIN)
        self._muestras = ft.Row(spacing=8, wrap=True)
        self._nombre_color = ft.Text(size=13, color=TINTA_SUAVE)
        self._previa = ft.Column(spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        async def elegir_logo(e):
            ruta = await self._elegir_archivo()
            if ruta:
                self._logo_nuevo = self._vista_logo.src = ruta
                self._pintar()

        izquierda = ft.Column([
            panel(ft.Column([
                _titulo("Datos", "Salen en el ticket, los PDF y las cotizaciones cuando tienen valor."),
                *self._campos.values()], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
            panel(ft.Column([
                _titulo("Apariencia"),
                ft.Row([ft.Container(self._vista_logo, padding=8, border=ft.Border.all(1, BORDE), border_radius=RADIO),
                        ft.OutlinedButton("Elegir logo", icon=ft.Icons.IMAGE_OUTLINED, on_click=elegir_logo)], spacing=12),
                ft.Column([ft.Text("Color principal", size=13, color=TINTA_SUAVE, weight=ft.FontWeight.W_600),
                           self._muestras, self._nombre_color,
                           ft.Row([ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=TINTA_SUAVE),
                                   ft.Text("El color nuevo se ve al reiniciar el POS.", size=13, color=TINTA_SUAVE)], spacing=6)],
                          spacing=8),
                self._bienvenida], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
            panel(ft.Column([
                _titulo("Reglas de venta"),
                self._metodo, *self._enteros.values()], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.START)),
        ], expand=3, spacing=12, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        derecha = ft.Container(ft.Column([ft.Text("Vista previa", size=13, color=TINTA_SUAVE), self._previa],
                                         scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                               expand=2, bgcolor=FONDO, border=ft.Border.all(1, BORDE), border_radius=RADIO, padding=16)
        self.contenido = ft.Row([izquierda, derecha], expand=True, spacing=12, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

    def cargar(self) -> None:
        if not configModel.cargada():  # los valores por defecto no se pueden mostrar como si fueran los guardados
            raise ConnectionError("sin conexión a la base de datos")
        guardado = configModel.todas()
        for clave, campo in self._campos.items():
            campo.value = guardado.get(clave, "")
        for clave, campo in self._enteros.items():
            campo.value = str(guardado.get(clave, ""))
        self._bienvenida.value = guardado.get("login_bienvenida", "")
        metodo = guardado.get("metodo_pago_inicial", "Transferencia")
        self._metodo.value = metodo if metodo in [m[0] for m in METODOS] else "Transferencia"
        color = str(guardado.get("color_marca", "")).upper()
        self._color = color if color in [c for _, c in PALETA_MARCA] else PALETA_MARCA[0][1]
        self._logo_nuevo, self.cargado = None, True
        self._vista_logo.src = logo_ui()
        self._pintar()

    def _elegir_color(self, color: str) -> None:
        self._color = color
        self._pintar()

    def _pintar(self, e=None) -> None:
        self._muestras.controls = [
            ft.Container(ft.Icon(ft.Icons.CHECK, color=ft.Colors.WHITE, size=22) if c == self._color else None,
                         width=40, height=40, bgcolor=c, border_radius=RADIO, alignment=ft.Alignment.CENTER,
                         tooltip=n, on_click=lambda e, c=c: self._elegir_color(c),
                         border=ft.Border.all(2, TINTA) if c == self._color else None)
            for n, c in PALETA_MARCA]
        self._nombre_color.value = next(n for n, c in PALETA_MARCA if c == self._color)
        azul, oscuro, _ = derivados(self._color)
        nombre = (self._campos["nombre_negocio"].value or "").strip() or "Mi negocio"
        eslogan = (self._campos["eslogan"].value or "").strip()
        bienvenida = (self._bienvenida.value or "").strip() or "Punto de venta"
        blanco = ft.Colors.WHITE
        logo = ft.Container(ft.Image(src=self._vista_logo.src, width=40, height=40, fit=ft.BoxFit.CONTAIN),
                            bgcolor=blanco, border_radius=RADIO, padding=6)
        self._previa.controls = [
            ft.Text("Cabecera", size=13, color=TINTA_SUAVE),
            ft.Container(ft.Row([logo, ft.Text(nombre, size=16, weight=ft.FontWeight.BOLD, color=blanco, expand=True,
                                               max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=12),
                         bgcolor=azul, padding=12, border_radius=RADIO),
            ft.Text("Pantalla de ingreso", size=13, color=TINTA_SUAVE),
            ft.Container(ft.Column([
                logo,
                ft.Text(nombre, size=24, weight=ft.FontWeight.BOLD, color=blanco, max_lines=2),
                ft.Text(bienvenida, size=14, color="#E6ECF5"),
                *([ft.Text(eslogan, size=13, color="#E6ECF5", italic=True)] if eslogan else []),
                ft.Container(width=40, height=4, bgcolor=COLOR_PENDIENTE, border_radius=2),
                ft.Container(ft.Text("Ingresar", color=blanco, weight=ft.FontWeight.W_600), bgcolor=azul, padding=10,
                             border_radius=RADIO, alignment=ft.Alignment.CENTER,
                             border=ft.Border.all(1, ft.Colors.with_opacity(0.4, blanco)))], spacing=8),
                bgcolor=oscuro, padding=24, border_radius=RADIO_PANEL)]
        self._pagina.update()

    def _enteros_validos(self):
        """{clave: texto} de los números válidos, o None (y se marca el campo) si alguno no lo es."""
        valores = {}
        for clave, (texto, minimo, maximo) in _ENTEROS.items():
            campo = self._enteros[clave]
            try:
                numero = int((campo.value or "").strip())
                if not minimo <= numero <= maximo:
                    raise ValueError
            except ValueError:
                campo.error = f"Escribe un número entre {minimo} y {maximo}."
                self._pagina.update()
                return None
            campo.error = None
            valores[clave] = str(numero)
        return valores

    def guardar(self, e=None) -> None:
        if not self.cargado:  # con los campos vacíos se borrarían los datos guardados
            self._notificar(self._pagina, "No se leyeron los datos. Toca Recargar (F5) y vuelve a intentar.", error=True)
            return
        valores = {clave: (campo.value or "").strip() for clave, campo in self._campos.items()}
        if not valores["nombre_negocio"]:
            self._notificar(self._pagina, "El nombre del negocio es obligatorio.", error=True)
            return
        enteros = self._enteros_validos()
        if enteros is None:
            self._notificar(self._pagina, "Revisa los números de las reglas de venta.", error=True)
            return
        anterior = configModel.obtener("color_marca", "")
        valores.update(enteros)
        valores.update(login_bienvenida=(self._bienvenida.value or "").strip(), metodo_pago_inicial=self._metodo.value or "Transferencia",
                       color_marca=self._color)
        try:
            if self._logo_nuevo:
                destino = ruta_logo_guardado()
                if not (os.path.exists(destino) and os.path.samefile(self._logo_nuevo, destino)):
                    shutil.copyfile(self._logo_nuevo, destino)
                valores["logo"] = LOGO_NEGOCIO
            configModel.guardar(valores)
        except Exception as error:
            self._avisar_error("No se pudo guardar los datos del negocio.", error)
            return
        try:  # ya quedó guardado: si la base falla al releer, solo se avisa
            self._pagina.title = titulo_ventana()
            self.cargar()
        except Exception as error:
            self._avisar_error("Se guardó, pero no se pudo volver a leer. Toca Recargar (F5).", error)
            return
        cambio = (anterior or PALETA_MARCA[0][1]).upper() != self._color
        self._notificar(self._pagina, "Datos del negocio guardados." + (" El color se ve al reiniciar el POS." if cambio else ""))
