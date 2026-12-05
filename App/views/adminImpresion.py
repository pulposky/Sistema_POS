"""Admin > Impresión: la impresora de este computador y el diseño del ticket, con vista previa."""

import io

import flet as ft

from models import configModel
from ui.componentes import boton_icono, confirmar, etiqueta, panel
from ui.tema import AZUL, AZUL_SUAVE, BORDE, COLOR_BORRAR, FONDO, RADIO, TINTA, TINTA_SUAVE
from utils import impresora
from utils.generarFactura import _buscar_impresora_xprinter, _crear_texto_ticket
from utils.marca import logo_ui

_GRUPOS = [  # (título del grupo, {opción: texto})
    ("Datos del negocio", {"logo": "Logo", "eslogan": "Eslogan", "nit": "NIT", "direccion": "Dirección", "ciudad": "Ciudad",
                           "telefono": "Teléfono", "whatsapp": "WhatsApp", "correo": "Correo", "red": "Página o red social"}),
    ("Datos de la venta", {"numero": "Número", "fecha": "Fecha", "cliente": "Cliente", "doc_cliente": "Documento del cliente",
                           "cajero": "Quién atendió", "metodo": "Método de pago", "codigo": "Código de cada producto",
                           "articulos": "Cantidad de artículos", "notas": "Notas de la venta"}),
    ("Totales", {"subtotal": "Subtotal", "descuento": "Descuento", "total_grande": "Total en letra grande",
                 "recibido": "Recibido", "cambio": "Cambio"}),
]
_ELEGIBLES = {"alinear": ("Encabezado", 190), "separador": ("Separador", 150), "letra": ("Tamaño de letra", 170),
              "logo_tam": ("Tamaño del logo", 170)}
_NUMEROS = {"espacio_prod": ("Espacio entre productos", 220, "{} línea(s) en blanco"),
            "lineas_fin": ("Líneas en blanco al final", 220, "{}"), "copias": ("Copias", 120, "{}")}
_MUESTRA = dict(
    id_factura=125, fecha_actual="03/12/2026 10:30 AM", etiqueta_documento="Factura",
    titulo_documento="FACTURA DE VENTA", nombre_cliente="Consumidor final", doc_cliente="-", nombre_usuario="Cajero 1",
    metodo_pago_txt="Efectivo", total=47000, dinero_recibido=50000, cambio=3000, mostrar_precios=True, es_mixto=False,
    notas="Entregar en portería",
    productos=[{"id": 1, "nombre": "Bisagra cierre lento 110°", "cantidad": 3, "unidad": "UND", "precio": 9500, "subtotal": 28500},
               {"id": 2, "nombre": "Pintura blanca galón", "cantidad": 1, "unidad": "UND", "precio": 18500, "subtotal": 18500}])


def _png(imagen) -> bytes:
    salida = io.BytesIO()
    imagen.convert("L").save(salida, "PNG")
    return salida.getvalue()


class Impresion:
    """Controles de la sección. `contenido` va en el panel; cargar() lee las impresoras y la configuración."""

    def __init__(self, pagina: ft.Page, notificar):
        self._pagina, self._notificar = pagina, notificar
        self._nombre, self._cargado, self._impresoras = "", False, []
        self._orden = list(impresora.BLOQUES)
        self._lista = ft.Column(spacing=8)
        self._papel = ft.Dropdown(label="Papel", width=340, on_select=self._pintar, options=[
            ft.dropdown.Option(key=c, text=t) for c, t in impresora.PAPELES.items()])
        self._texto_campos = {
            "titulo": ft.TextField(label="Título del documento (vacío: FACTURA DE VENTA)", max_length=40, on_change=self._pintar),
            "encabezado": ft.TextField(label="Líneas debajo del nombre del negocio", multiline=True, min_lines=2, max_lines=3,
                                       on_change=self._pintar),
            "mensaje": ft.TextField(label="Mensaje final", max_length=80, on_change=self._pintar),
            "pie": ft.TextField(label="Otras líneas al final (horario, garantía...)", multiline=True, min_lines=2,
                                max_lines=4, on_change=self._pintar),
            "qr_texto": ft.TextField(label="Texto o enlace del QR (red social, WhatsApp, Nequi)", max_length=200,
                                     on_change=self._pintar)}
        self._casillas = {c: ft.Checkbox(label=t, on_change=self._pintar) for _, g in _GRUPOS for c, t in g.items()}
        for c, t in {"nombre_grande": "Nombre del negocio en letra grande", "compacto": "Productos compactos (una línea)",
                     "qr": "Imprimir código QR", "cortar": "Cortar el papel al final",
                     "cajon": "Abrir el cajón al cobrar en efectivo"}.items():
            self._casillas[c] = ft.Checkbox(label=t, on_change=self._pintar)
        self._elegibles = {c: ft.Dropdown(label=t, width=ancho, on_select=self._pintar, options=[
            ft.dropdown.Option(key=k, text=v) for k, v in impresora.ELEGIBLES[c].items()]) for c, (t, ancho) in _ELEGIBLES.items()}
        self._numeros = {c: ft.Dropdown(label=t, width=ancho, on_select=self._pintar, options=[
            ft.dropdown.Option(key=str(n), text=f.format(n)) for n in range(minimo, maximo + 1)])
            for c, (t, ancho, f) in _NUMEROS.items() for minimo, maximo, _ in [impresora.NUMEROS[c]]}
        self._cuadro_orden = ft.Column(spacing=4)
        self._logo = ft.Image(src=logo_ui(), width=110, height=110, fit=ft.BoxFit.CONTAIN)
        self._qr = ft.Image(src=b"", width=120, height=120, fit=ft.BoxFit.CONTAIN, visible=False)
        self._texto = ft.Column(spacing=0, tight=True)
        self._hoja = ft.Container(
            ft.Column([self._logo, self._texto, self._qr], horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
            bgcolor=ft.Colors.WHITE, border=ft.Border.all(1, BORDE), padding=16)

        def titulo(texto, ayuda):
            return ft.Column([ft.Text(texto, size=15, weight=ft.FontWeight.BOLD, color=TINTA),
                              ft.Text(ayuda, size=13, color=TINTA_SUAVE)], spacing=0)

        def casillas(claves, ancho=230):
            return ft.Row([ft.Container(self._casillas[c], width=ancho) for c in claves], wrap=True, spacing=8, run_spacing=0)

        stretch = ft.CrossAxisAlignment.STRETCH
        self.contenido = ft.Row([
            ft.Column([
                panel(ft.Column([
                    titulo("Impresora", f"Solo para este computador ({impresora.EQUIPO}). Cada caja elige la suya."),
                    self._lista, self._papel], spacing=12)),
                panel(ft.Column([
                    titulo("Textos", "Igual en todas las cajas. Los datos del negocio se cambian en Negocio."),
                    *[self._texto_campos[c] for c in ("titulo", "encabezado", "mensaje", "pie")]],
                    spacing=12, horizontal_alignment=stretch)),
                panel(ft.Column([
                    titulo("Qué sale", "Los datos que el negocio no tenga escritos no aparecen aunque estén marcados."),
                    *[ft.Column([ft.Text(g, size=13, color=TINTA_SUAVE, weight=ft.FontWeight.W_600), casillas(list(o))], spacing=0)
                      for g, o in _GRUPOS]], spacing=12, horizontal_alignment=stretch)),
                panel(ft.Column([
                    titulo("Orden de los bloques", "Sube o baja cada bloque con las flechas."),
                    self._cuadro_orden], spacing=12, horizontal_alignment=stretch)),
                panel(ft.Column([
                    titulo("Cómo se ve", "La letra pequeña deja más columnas por línea."),
                    ft.Row([*self._elegibles.values(), *[self._numeros[c] for c in ("espacio_prod", "lineas_fin")]],
                           wrap=True, spacing=12, run_spacing=12),
                    casillas(["nombre_grande", "compacto"], 300)], spacing=12, horizontal_alignment=stretch)),
                panel(ft.Column([
                    titulo("Código QR", "Sale al final del ticket, antes de cortar. Útil para red social, WhatsApp o Nequi."),
                    casillas(["qr"]), self._texto_campos["qr_texto"]], spacing=12, horizontal_alignment=stretch)),
                panel(ft.Column([
                    titulo("Al imprimir", "Aplica al cobrar una venta; las reimpresiones, la prueba y el cierre salen una vez."),
                    self._numeros["copias"], casillas(["cortar", "cajon"]),
                    ft.OutlinedButton("Volver al diseño original", icon=ft.Icons.RESTORE, on_click=self._restaurar)],
                    spacing=12, horizontal_alignment=ft.CrossAxisAlignment.START)),
            ], expand=3, spacing=12, scroll=ft.ScrollMode.AUTO, horizontal_alignment=stretch),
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
            self._aplicar(impresora.diseno())
            self._cargado = True
        self._logo.src = logo_ui()
        self._pintar()

    def _aplicar(self, d: dict) -> None:
        """Pone un diseño en los controles."""
        for c, casilla in self._casillas.items():
            casilla.value = d[c]
        for c, campo in self._texto_campos.items():
            campo.value = d[c]
        for c, lista in self._elegibles.items():
            lista.value = d[c]
        for c, lista in self._numeros.items():
            lista.value = str(d[c])
        self._orden = d["orden"].split(",")

    def _diseno(self) -> dict:
        return impresora.normalizar({
            "papel": self._papel.value or "58", "orden": ",".join(self._orden),
            **{c: bool(casilla.value) for c, casilla in self._casillas.items()},
            **{c: (campo.value or "").strip() for c, campo in self._texto_campos.items()},
            **{c: lista.value for c, lista in self._elegibles.items()},
            **{c: lista.value for c, lista in self._numeros.items()}})

    def _mover(self, bloque: str, paso: int) -> None:
        i = self._orden.index(bloque)
        j = i + paso
        if 0 <= j < len(self._orden):
            self._orden[i], self._orden[j] = self._orden[j], self._orden[i]
            self._pintar()

    def _restaurar(self, e=None) -> None:
        def responder(si: bool) -> None:
            if si:
                self._aplicar(impresora.normalizar({"papel": self._papel.value}))
                self._pintar()
                self.guardar()
        confirmar(self._pagina, "¿Volver al diseño original del ticket? Se pierden los cambios del diseño en todas las cajas.", responder)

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

        self._cuadro_orden.controls = [
            ft.Row([ft.Text(f"{i}. {impresora.BLOQUES[b]}", size=14, color=TINTA, expand=True),
                    boton_icono(ft.Icons.ARROW_UPWARD, "Subir", lambda b=b: self._mover(b, -1)),
                    boton_icono(ft.Icons.ARROW_DOWNWARD, "Bajar", lambda b=b: self._mover(b, 1))], spacing=4)
            for i, b in enumerate(self._orden, 1)]

        estilo = self._diseno()
        tamano = 10 if estilo["letra"] == "pequena" else 13
        self._logo.visible = estilo["logo"]
        self._logo.width = self._logo.height = {"pequeno": 70, "mediano": 110, "grande": 160}[estilo["logo_tam"]]
        qr = impresora.imagen_qr(estilo["qr_texto"], 160) if estilo["qr"] and estilo["qr_texto"] else None
        self._qr.visible = qr is not None
        if qr is not None:
            self._qr.src = _png(qr)
        filas, _ = impresora.sin_final(impresora.separar(_crear_texto_ticket(**_MUESTRA, diseno=estilo, marcas=True)))
        self._texto.controls = [
            ft.Text(linea or " ", font_family="Consolas", size=tamano * 2 if marca == "G" else tamano, color=ft.Colors.BLACK,
                    no_wrap=True, weight=ft.FontWeight.BOLD if marca == "G" or (
                        estilo["total_grande"] and linea.startswith("TOTAL:")) else None)
            for marca, linea in filas]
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
        texto = _crear_texto_ticket(**_MUESTRA, diseno=estilo, marcas=True)

        def imprimir():  # en otro hilo: una impresora virtual abre su ventana y congelaría el POS
            destino = nombre or _buscar_impresora_xprinter()
            if impresora.imprimir(texto, destino, dict(estilo, copias=1), virtual=True):
                self._notificar(self._pagina, f"Prueba enviada a {destino}.")
            else:
                self._notificar(self._pagina, f"No se pudo imprimir en {destino}. Revisa que esté encendida.", error=True)
        self._pagina.run_thread(imprimir)
