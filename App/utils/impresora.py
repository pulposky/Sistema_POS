"""Impresora de este computador y diseño del ticket (pos_config).
La impresora y el papel son de cada equipo; el diseño es común a todas las cajas."""

import os

import win32con
import win32print

from models import configModel
from utils.marca import datos_negocio

EQUIPO = os.environ.get("COMPUTERNAME", "equipo")[:20]
PAPELES = {"58": "Rollo de 58 mm", "80": "Rollo de 80 mm", "hoja": "Hoja normal (impresora de oficina)"}
_COLUMNAS = {"58": 32, "80": 48, "hoja": 48}
_PUNTOS = {"58": 384, "80": 576}  # ancho imprimible del cabezal a 203 ppp
OPCIONES = ("logo", "nit", "direccion", "telefono", "cliente", "cajero", "codigo", "total_grande", "cortar")


def _es_virtual(p: dict) -> bool:
    """True si no imprime en papel (PDF, OneNote...): suelen abrir una ventana para guardar."""
    return any(v in f"{p['pPortName']} {p['pDriverName']}".lower()
               for v in ("nul:", "portprompt", "onenote", "print to pdf", "virtual", "xps document"))


def instaladas() -> list[dict]:
    """Todas las impresoras de Windows: nombre, predeterminada, virtual (guarda un archivo) y desconectada."""
    try:
        predeterminada = win32print.GetDefaultPrinter()
    except Exception:
        predeterminada = ""
    tipo = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return [{
        "nombre": p["pPrinterName"],
        "predeterminada": p["pPrinterName"] == predeterminada,
        "virtual": _es_virtual(p),
        "desconectada": bool(p["Attributes"] & win32print.PRINTER_ATTRIBUTE_WORK_OFFLINE),
    } for p in win32print.EnumPrinters(tipo, None, 2)]


def de_este_equipo() -> tuple[str, str]:
    """(nombre, papel) guardados para este computador; nombre vacío = buscar una XPrinter."""
    guardado = configModel.todas()
    papel = guardado.get(f"papel_{EQUIPO}")
    return guardado.get(f"impresora_{EQUIPO}") or "", papel if papel in PAPELES else "58"


def diseno() -> dict:
    """Diseño guardado del ticket, con el papel de este equipo."""
    guardado = configModel.todas()
    return {"mensaje": guardado.get("ticket_mensaje", ""), "pie": guardado.get("ticket_pie", ""),
            "papel": de_este_equipo()[1], **{o: guardado.get(f"ticket_{o}", "1") == "1" for o in OPCIONES}}


def guardar(nombre: str, papel: str, nuevo: dict) -> None:
    configModel.guardar({f"impresora_{EQUIPO}": nombre, f"papel_{EQUIPO}": papel,
                         "ticket_mensaje": nuevo["mensaje"], "ticket_pie": nuevo["pie"],
                         **{f"ticket_{o}": "1" if nuevo[o] else "0" for o in OPCIONES}})


def columnas(papel: str) -> int:
    return _COLUMNAS[papel]


def _logo(ancho: int):
    """Logo del negocio en blanco y negro, centrado en el ancho pedido y de máximo 240 puntos de alto
    (las térmicas económicas fallan con bloques de más de 255)."""
    from PIL import Image, ImageOps
    with Image.open(datos_negocio()["logo"]) as original:
        imagen = original.convert("RGBA")
    fondo = Image.new("RGBA", imagen.size, "white")
    imagen = Image.alpha_composite(fondo, imagen).convert("L")
    imagen = ImageOps.contain(imagen, (ancho, 240))
    lienzo = Image.new("L", (ancho, imagen.height), "white")
    lienzo.paste(imagen, ((ancho - imagen.width) // 2, 0))
    return lienzo.convert("1")


def datos_termica(texto: str, estilo: dict, con_logo: bool) -> bytes:
    """Bytes ESC/POS del ticket."""
    salida = b"\x1b@\x1bt\x02"  # iniciar y página de códigos 850
    if con_logo and estilo["logo"]:
        try:
            ancho = _PUNTOS[estilo["papel"]] // 2 // 8 * 8
            imagen = _logo(ancho)
            puntos = bytes(b ^ 0xFF for b in imagen.tobytes())  # en la térmica 1 es negro
            salida += (b"\x1ba\x01\x1dv0\x00" + (ancho // 8).to_bytes(2, "little") + imagen.height.to_bytes(2, "little")
                       + puntos + b"\n\x1ba\x00")
        except Exception as err:
            print(f"No se pudo preparar el logo del ticket: {err}")  # el ticket sale igual, sin logo
    for linea in texto.split("\r\n"):
        datos = linea.encode("cp850", errors="replace")
        if estilo["total_grande"] and linea.startswith("TOTAL:"):
            datos = b"\x1b!\x18" + datos + b"\x1b!\x00"  # negrita y doble alto: no cambia las columnas
        salida += datos + b"\r\n"
    return salida + (b"\x1dV\x42\x00" if estilo["cortar"] else b"")


def _imprimir_termica(nombre: str, datos: bytes) -> None:
    impresora = win32print.OpenPrinter(nombre)
    try:
        win32print.StartDocPrinter(impresora, 1, ("Ticket POS", None, "RAW"))
        win32print.StartPagePrinter(impresora)
        win32print.WritePrinter(impresora, datos)
        win32print.EndPagePrinter(impresora)
        win32print.EndDocPrinter(impresora)
    finally:
        win32print.ClosePrinter(impresora)


def _imprimir_hoja(nombre: str, texto: str, estilo: dict, con_logo: bool, archivo: str | None = None) -> None:
    """Impresora de oficina: se dibuja el ticket con el controlador de Windows (no entiende ESC/POS)."""
    import win32ui
    lienzo = win32ui.CreateDC()
    lienzo.CreatePrinterDC(nombre)
    try:
        ppp = lienzo.GetDeviceCaps(win32con.LOGPIXELSY)
        fin = lienzo.GetDeviceCaps(win32con.VERTRES) - ppp // 2
        margen = ppp // 2

        def fuente(puntos, peso):
            return win32ui.CreateFont({"name": "Consolas", "height": -round(puntos * ppp / 72), "weight": peso})

        normal, grande = fuente(10, 400), fuente(13, 700)
        lienzo.StartDoc("Ticket POS", archivo)
        lienzo.StartPage()
        y = margen
        if con_logo and estilo["logo"]:
            try:
                from PIL import ImageWin
                imagen = _logo(240)
                alto = round(ppp * imagen.height / imagen.width)
                ImageWin.Dib(imagen.convert("RGB")).draw(lienzo.GetHandleOutput(), (margen, y, margen + ppp, y + alto))
                y += alto + ppp // 8
            except Exception as err:
                print(f"No se pudo preparar el logo del ticket: {err}")  # el ticket sale igual, sin logo
        for linea in texto.split("\r\n"):
            es_total = estilo["total_grande"] and linea.startswith("TOTAL:")
            paso = ppp // (4 if es_total else 6)
            if y + paso > fin:
                lienzo.EndPage()
                lienzo.StartPage()
                y = margen
            lienzo.SelectObject(normal)
            if es_total:  # la letra grande ocupa más: el valor se alinea midiendo, no con espacios
                derecha = margen + lienzo.GetTextExtent("-" * _COLUMNAS["hoja"])[0]
                lienzo.SelectObject(grande)
                valor = linea.split()[-1]
                lienzo.TextOut(margen, y, "TOTAL:")
                lienzo.TextOut(derecha - lienzo.GetTextExtent(valor)[0], y, valor)
            else:
                lienzo.TextOut(margen, y, linea)
            y += paso
        lienzo.EndPage()
        lienzo.EndDoc()
    except Exception:
        try:
            lienzo.AbortDoc()  # que no quede media hoja en la cola
        except Exception:
            pass
        raise
    finally:
        lienzo.DeleteDC()


def imprimir(texto: str, nombre: str, estilo: dict, con_logo: bool = True, virtual: bool = False) -> bool:
    """Imprime el ticket; False si no se pudo (nunca lanza). Las impresoras virtuales se saltan salvo que se
    pidan: su ventana de guardar congelaría el cobro, y sin impresora el POS ya ofrece el PDF."""
    try:
        if not virtual:
            abierta = win32print.OpenPrinter(nombre)
            try:
                if _es_virtual(win32print.GetPrinter(abierta, 2)):
                    return False
            finally:
                win32print.ClosePrinter(abierta)
        if estilo["papel"] == "hoja":
            _imprimir_hoja(nombre, texto, estilo, con_logo)
        else:
            _imprimir_termica(nombre, datos_termica(texto, estilo, con_logo))
        return True
    except Exception as err:
        print(f"No se pudo imprimir en {nombre}: {err}")
        return False
